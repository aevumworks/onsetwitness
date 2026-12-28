"""CPU-only factorial replay of Moonshine's pinned convolution/normalization prefix."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import torch
from torch import nn

PIN = "c8e364b018ce87a1e3d8887e308aa0c4015e89321e4078e54af1ff3b1eab1a2b"


def load_prefix(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Unexpected upstream source digest")
    tree = ast.parse(data)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MoonshineEncoder")
    init = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
    forward = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "forward")
    assignments = [n for n in init.body if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) in
                   {"self.conv1", "self.conv2", "self.conv3", "self.groupnorm"}]
    assert len(assignments) == 4
    prefix = forward.body[1:7]
    assert len(prefix) == 6 and ast.unparse(prefix[-1]) == "hidden_states = hidden_states.permute(0, 2, 1)"
    model = SimpleNamespace()
    scope = {"self": model, "nn": nn, "embed_dim": 4}
    exec(compile(ast.Module(body=assignments, type_ignores=[]), str(path), "exec"), scope)
    # Only these six pinned tensor operations; no encoder imports or model weights.
    code = [compile(ast.Module(body=[stmt], type_ignores=[]), str(path), "exec") for stmt in prefix]
    with torch.no_grad():
        for ix, layer in enumerate((model.conv1, model.conv2, model.conv3)):
            values = torch.arange(layer.weight.numel(), dtype=torch.float64).reshape(layer.weight.shape)
            layer.double()
            layer.weight.copy_(((values % 9) - 4) / (30 + ix))
            if layer.bias is not None:
                layer.bias.fill_(0.03)
        model.groupnorm.double()
        model.groupnorm.weight.copy_(torch.tensor([1., 0.9, 1.1, 0.8], dtype=torch.float64))
        model.groupnorm.bias.copy_(torch.tensor([0.1, -0.1, 0.05, -0.05], dtype=torch.float64))
    mask_block = forward.body[7:9]
    assert ast.unparse(mask_block[0]) == "output_attention_mask = None"
    assert isinstance(mask_block[1], ast.If)
    base = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MoonshinePreTrainedModel")
    length_method = next(n for n in base.body if isinstance(n, ast.FunctionDef) and n.name == "_get_feat_extract_output_lengths")
    exec(compile(ast.Module(body=[length_method], type_ignores=[]), str(path), "exec"), {"torch": torch}, scope)
    from functools import partial
    model._get_feat_extract_output_lengths = partial(scope["_get_feat_extract_output_lengths"], model)
    mask_code = compile(ast.Module(body=mask_block, type_ignores=[]), str(path), "exec")
    return model, code, mask_code


def lengths(size):
    result = []
    for k, stride in ((127, 64), (7, 3), (3, 2)):
        size = max(0, (size - k) // stride + 1)
        result.append(size)
    return result


def execute(model, code, audio, valid, crop_normalization):
    scope = {"self": model, "nn": nn, "input_values": audio}
    for ix, op in enumerate(code):
        if ix == 2 and crop_normalization:
            states = scope["hidden_states"]
            cropped = torch.zeros_like(states)
            for i, samples in enumerate(valid):
                n = lengths(samples)[0]
                cropped[i:i+1, :, :n] = model.groupnorm(states[i:i+1, :, :n])
            scope["hidden_states"] = cropped
        else:
            exec(op, scope)
    return scope["hidden_states"]


def replay(path):
    torch.set_num_threads(1)
    model, code, mask_code = load_prefix(path)
    cases = []
    with torch.no_grad():
        for short, long in ((32000, 32000), (31999, 64000), (32000, 176000), (32001, 176000)):
            t = torch.arange(long, dtype=torch.float64)
            short_audio = (torch.sin(t[:short] / 17) + torch.cos(t[:short] / 41)) * 0.2
            other = torch.cos(t / 29) * 0.3
            batch = torch.stack((nn.functional.pad(short_audio, (0, long-short)), other))
            valid = (short, long)
            n = lengths(short)[-1]
            ref = execute(model, code, short_audio[None, :], [short], False)
            assert ref.shape[1] == n
            padded_length = lengths(long)[-1]
            mask = torch.arange(long)[None, :] < torch.tensor(valid)[:, None]
            # Execute the actual pinned mask block; independently compute full receptive windows.
            mask_scope = {"self": model, "attention_mask": mask}
            exec(mask_code, mask_scope)
            old_mask = mask_scope["output_attention_mask"]
            long_ref = execute(model, code, other[None, :], [long], False)
            expected_mask = torch.arange(padded_length)[None, :] < torch.tensor([lengths(x)[-1] for x in valid])[:, None]
            for norm in (False, True):
                output = execute(model, code, batch, valid, norm)
                assert output.shape[1] == padded_length
                equivalent = bool(torch.allclose(output[0:1, :n], ref, atol=1e-9, rtol=1e-9))
                assert equivalent == (norm or short == long)
                assert torch.allclose(output[1:2], long_ref, atol=1e-9, rtol=1e-9)
                for mask_fix in (False, True):
                    observed = expected_mask if mask_fix else old_mask
                    exact = bool(torch.equal(observed, expected_mask))
                    cases.append({"short_samples": short, "batch_width": long,
                                  "normalize_valid_prefix": norm, "mask_valid_windows": mask_fix,
                                  "same_valid_activations": equivalent, "same_mask": exact,
                                  "active_short_frames": int(observed[0].sum()),
                                  "true_short_frames": n, "accepted": equivalent and exact})
    assert sum(c["accepted"] for c in cases) == 7
    return {"source_sha256": PIN, "torch": torch.__version__, "device": "cpu",
            "model_weights_loaded": False, "tolerance": "atol=rtol=1e-9", "cases": cases}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    print(json.dumps(replay(p.parse_args().source), sort_keys=True))
