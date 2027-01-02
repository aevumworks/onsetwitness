"""Execute discovered tests and require explicitly designated test IDs to pass."""
import argparse
import json
import shutil
import subprocess
import unittest

CORE = (
    "test_wave_stem_kit.StemKitTests.test_downloaded_source_and_four_receipts",
    "test_wave_stem_pack.StemPackTests.test_role_and_member_contract",
    "test_wave_stem_pack.StemPackTests.test_source_pin_and_no_overwrite",
    "test_bounded_wav_audit.BoundedWavAuditTests.test_native_wav_extent_and_absolute_witnesses",
    "test_bounded_wav_audit.BoundedWavAuditTests.test_ties_and_invalid_extent",
    "test_bounded_wav_audit.BoundedWavAuditTests.test_cli_absolute_witness_and_read_only",
    "test_voice_stage_receipt.StageTests.test_exhaustive_boundary_attribution",
    "test_voice_stage_receipt.StageTests.test_progress_and_other_task_do_not_credit_answer",
    "test_voice_stage_receipt.StageTests.test_batch_matches_independent_single_reports_and_named_owners",
    "test_voice_stage_receipt.StageTests.test_batch_incomplete_late_and_progress_are_distinct",
    "test_voice_stage_receipt.StageTests.test_batch_cli_pin_and_exit_codes",
    "test_rendered_voice_marker_evidence.RenderedEvidenceTests.test_recorded_native_marker_clock_and_ownership",
    "test_voice_stream_marker_receipt.Tests.test_progress_is_not_answer",
    "test_voice_stream_marker_receipt.Tests.test_wrong_owner_and_post_cancel_separate",
    "test_rational_frame_clock.ClockTests.test_bounded_discrepancy_evidence_preserves_count_and_order",
    "test_chunk_resample_review.ChunkResampleTests.test_block_skip_matches_direct_pcm_reference",
    "test_onset.PowerTests.test_exhaustive_start_ranges",
    "test_onset.PowerTests.test_stream_api_retains_exact_fraction_and_order",
    "test_silence_interval_receipt.SilenceIntervalTests.test_exhaustive_clock_and_roster",
    "test_silence_interval_receipt.SilenceIntervalTests.test_ordered_overlap_and_unordered_fallback",
    "test_silence_interval_receipt.SilenceIntervalTests.test_captured_native_packetization",
    "test_mp3_join_receipt.MP3JoinTests.test_contract_bounds_and_relative_paths",
    "test_mp3_join_to_wav.MP3PCMTests.test_no_overwrite_even_on_publication_race",
    "test_opus_gain_receipt.OpusGainTests.test_literal_gain_presence_and_invalid_duplicates",
    "test_pcm_fragment_floor.PCMFragmentTests.test_every_two_part_split",
    "test_pcm_delivery_queue.QueueTests.test_finish_then_drain",
    "test_pcm_delivery_queue.QueueTests.test_cancel_reserved_async",
    "test_pcm_delivery_queue.QueueTests.test_backpressure_no_mutation",
    "test_pcm_delivery_queue.QueueTests.test_seeded_fragment_paths",
    "test_pcm_delivery_queue.QueueTests.test_invalid_replacement",
    "test_linear_2x_marker.LinearMarkerTests.test_all_partitions",
    "test_linear_2x_marker.LinearMarkerTests.test_no_cross_grant_lookahead",
    "test_pcm_fragment_floor.PCMFragmentTests.test_interruption_and_tail",
    "test_wave_loop_receipt.WaveLoopTests.test_declaration_controls",
    "test_riff_extent.RiffExtentTests.test_reject_ambiguous_or_inconsistent_layout_allow_metadata",
    "test_wave_cue_receipt.WaveCueReceiptTest.test_same_pcm_changed_label_or_offset",
    "test_wave_bwf_origin_receipt.BWFOriginTests.test_zero_presence_high_word_and_cli",
    "test_verify_tests.ReceiptResultTest.test_only_actual_success_is_recorded",
    "test_opus_boundary_receipt.OpusBoundaryTests.test_crc_and_supported_header",
    "test_float_wave_receipt.FloatWaveTests.test_exact_categories_and_format_bounds",
    "test_float_wave_receipt.FloatWaveTests.test_zero_block_skip_keeps_exact_first_positions",
    "test_float_resample_receipt.FloatResampleTests.test_channel_runs_and_bounds",
    "test_float_resample_receipt.FloatResampleTests.test_finite_block_fast_path_preserves_nonfinite_channel_ranges",
    "test_peak_policy_review.PeakPolicy.test_near_boundary_and_distinct_gates",
    "test_mono_sum_review.MonoSumReviewTests.test_exact_block_ratio_against_fraction_oracle",
    "test_mono_sum_review.MonoSumReviewTests.test_silent_blocks_and_partial_tail_exact",
    "test_causal_mask_receipt.MaskTests.test_independent_exact_causal_output_length",
    "test_causal_mask_receipt.MaskTests.test_cli_positions_and_count",
    "test_ordered_audio_window.WindowTests.test_order_and_bounded_admission",
    "test_ordered_audio_window.WindowTests.test_close_and_failure",
    "test_ordered_audio_window.WindowTests.test_empty_and_oversized_chunks",
    "test_voice_floor.FloorTests.test_same_owner_restarts_and_stale_terminal",
    "test_voice_floor.FloorTests.test_permutation_and_duplicate_controls",
    "test_voice_floor.FloorTests.test_invalid_chunk_unknown_count_and_no_state_change",
    "test_browser_voice_oracle.BrowserVoiceOracleTests.test_frame_coverage_not_just_count",
)
NATIVE = (
    "test_chunk_resample_review.ChunkResampleTests.test_native_equal_length_reset_and_fractional_cut_drift",
    "test_chunk_resample_review.ChunkResampleTests.test_cli_wav_unchanged_and_exit",
    "test_silence_interval_receipt.SilenceIntervalTests.test_native_frame_packet_controls",
    "test_mp3_join_receipt.MP3JoinTests.test_actual_concat_preserves_packet_roster_but_extends_pcm",
    "test_mp3_join_to_wav.MP3PCMTests.test_native_independent_decode_reconstructs_exact_timeline",
    "test_opus_gain_receipt.OpusGainTests.test_native_remux_tags_preserve_samples_but_change_gain_declaration",
    "test_pcm_fragment_floor.PCMFragmentTests.test_native_stereo_frame_identity",
    "test_wave_loop_sndfile_review.NativeSamplerProjectionTests.test_native_loop_endpoints_modes_and_lost_identity",
    "test_wave_loop_receipt.WaveLoopTests.test_native_stream_copy_loop_declaration_loss",
    "test_wave_cue_receipt.WaveCueReceiptTest.test_actual_ffmpeg_stream_copy_loses_cues",
    "test_wave_bwf_origin_receipt.BWFOriginTests.test_native_copy_origin_independent_of_pcm",
    "test_loudness_projection.LoudnessProjectionTests.test_native_dual_mono_and_duplicated_stereo",
    "test_peak_policy_review.PeakPolicy.test_native_equal_sample_peaks_different_filter_peaks",
    "test_opus_boundary_receipt.OpusBoundaryTests.test_actual_native_boundaries",
    "test_float_wave_receipt.FloatWaveTests.test_actual_float_to_integer_hides_nonfinite_categories",
    "test_float_wave_receipt.FloatWaveTests.test_actual_native_silent_float_blocks",
    "test_float_resample_receipt.FloatResampleTests.test_actual_single_nan_resampling_spreads_and_integer_masks",
)


class ReceiptResult(unittest.TextTestResult):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.passed=set()

    def addSuccess(self,test):
        self.passed.add(test.id())
        super().addSuccess(test)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native",action="store_true")
    args=p.parse_args()
    if args.native:
        for tool in ("ffmpeg","ffprobe"):
            if not shutil.which(tool):
                p.exit(2,f"required native tool missing: {tool}\n")
            print(subprocess.check_output([tool,"-version"],text=True).splitlines()[0],flush=True)
    loader=unittest.defaultTestLoader
    if args.native:
        suite=loader.discover(".")
    else:
        suite=loader.loadTestsFromNames(("test_onset",*(name for name in CORE if not name.startswith("test_onset."))))
    result=unittest.TextTestRunner(verbosity=2,resultclass=ReceiptResult).run(suite)
    required=set(CORE+(NATIVE if args.native else ()))
    missing=sorted(required-result.passed)
    print(json.dumps({"tests":result.testsRun,"skipped":len(result.skipped),
                      "required_passed":sorted(required & result.passed),
                      "required_not_passed":missing,"suite_success":result.wasSuccessful()}))
    return 0 if result.wasSuccessful() and not missing else 1


if __name__=="__main__":
    raise SystemExit(main())
