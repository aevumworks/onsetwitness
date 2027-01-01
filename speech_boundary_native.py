"""Native local SDK splitter; fictional text only, no models or audio."""
import json,re,sys
from importlib.metadata import version
from pathlib import Path
import hashlib,runpy
from speech_boundary_receipt import review,projection
FIXTURES=[
 ("english",["Our lantern is shining near the window.","The path is clear for the next visitor."],"Now a final note"," "),
 ("urdu",["آج باغ میں بہت سے پھول کھلے ہیں۔","ہم شام کو دوبارہ یہاں آئیں گے۔"],"اب اگلی بات"," "),
 ("urdu-abbrev",["پی۔ایچ۔ڈی کی کتاب میز پر رکھی ہے۔","یہ کتاب پڑھنے کے لیے بہت مفید ہے۔"],"مزید بات"," "),
 ("arabic",["هل رأيت النجوم في السماء الليلة؟","هل سنزور المكتبة يوم غد؟"],"ثم نعود"," "),
 ("armenian",["Այսօր մենք զբոսնում ենք մեծ այգում։","Վաղը նորից կայցելենք գրադարանը։"],"Եվ հետո"," "),
 ("hindi",["आज बगीचे में बहुत सुंदर फूल खिले हैं।","कल हम फिर यहाँ आने वाले हैं।"],"अब अगली बात"," "),
 ("chinese",["今天我们一起去很远的公园看新鲜漂亮的花朵。","明天我们还打算一起到图书馆阅读许多有趣的书。"],"接下来",""),
]
def replay(example=False,source=None):
    if source is None:
        from agents.voice.utils import get_sentence_based_splitter
        label_version=version("openai-agents")
    else:
        if hashlib.sha256(Path(source).read_bytes()).hexdigest()!="2c8d2713b17c4e49d6c4949c5f8d5a4714a2088ce1ae413fcf1ecfce6e148abd":
            raise ValueError("pinned upstream source digest differs")
        get_sentence_based_splitter=runpy.run_path(source)["get_sentence_based_splitter"]
        label_version="1f447a8bb80038fcd9e7db494eb5b86b84a4d34b"
    rows=[]; first=None
    for label,sentences,tail,sep in FIXTURES:
      text=sep.join(sentences+[tail]);ends=[];pos=0
      for s in sentences:
        pos+=len(s);ends.append(pos);pos+=len(sep)
      for stride in (1,3,7,13):
        chunks=[text[i:i+stride] for i in range(0,len(text),stride)]
        for minimum in (1,20):
          splitter=get_sentence_based_splitter(min_sentence_length=minimum)
          held="";emissions=[]
          for chunk in chunks:
            out,held=splitter(held+chunk);emissions.append(out)
          data={"text":text,"ends":ends,"chunks":chunks,"emissions":emissions,"min_chars":minimum}
          result=review(**data)
          assert projection("".join(emissions)+held)==projection(text)
          rows.append({"language":label,"stride":stride,"min_chars":minimum,"matches":result["matches"],"mismatch_steps":len(result["mismatch_steps"]),"expected_first":result["expected_first"],"observed_first":result["observed_first"],"prefix_preserved":result["observed_prefix_preserved"],"final_projection_preserved":True})
          if first is None and not result["matches"]:first=data
    return first if example else {"agents":label_version,"rows":rows}
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source");p.add_argument("--example",action="store_true");a=p.parse_args()
    print(json.dumps(replay(a.example,a.source),ensure_ascii=False,indent=2))
