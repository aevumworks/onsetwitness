"""Compare sample peak and FFmpeg's reported input peak with an explicit threshold."""
import argparse
from decimal import Decimal, InvalidOperation
import json, math, re
from pathlib import Path
import subprocess, wave
from loudness_projection import inspect

def threshold(text):
    if not isinstance(text,str) or not re.fullmatch(r'-?(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,3})?',text):
        raise ValueError('ordinary explicit dB threshold required')
    n=Decimal(text)
    if not Decimal('-100')<=n<=0:raise ValueError('threshold must be -100 through 0 dB')
    return n

def review(measurement,cap):
    cap=threshold(cap)
    peak=measurement['sample_peak']
    reported=Decimal(str(measurement['filter_reported_peak_dbtp']))
    if type(peak) is not int or not 0<peak<=32768 or not reported.is_finite():raise ValueError('finite nonzero peak evidence required')
    sample=20*math.log10(peak/32768)
    sample_db=Decimal(str(sample))
    # The native JSON reports rounded decimal peak values. Treat a one
    # hundredth dB neighborhood as inconclusive, not a precision promise.
    sample_status='pass' if sample_db<=cap else 'fail'
    report_status='near_boundary' if abs(reported-cap)<=Decimal('0.01') else ('pass' if reported<cap else 'fail')
    matched=False if 'fail' in (sample_status,report_status) else (None if report_status=='near_boundary' else True)
    return {'matches':matched,'limit_db':str(cap),'sample_peak_dbfs':round(sample,6),
            'sample_policy':sample_status,'reported_filter_peak_dbtp':str(reported),
            'reported_filter_policy':report_status,'pcm_sha256':measurement['pcm_sha256'],
            'sample_rate':measurement['sample_rate'],'frames':measurement['frames'],'channels':measurement['channels'],
            'scope':'pcm16_sample_peak_and_native_loudnorm_reported_input_peak_not_true_peak_certification'}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('wav',type=Path);p.add_argument('--max-db',required=True);p.add_argument('--mono-as',choices=('single','dual'),required=True);a=p.parse_args(argv)
    try:threshold(a.max_db);r=review(inspect(a.wav,a.mono_as),a.max_db)
    except (OSError,ValueError,TypeError,KeyError,InvalidOperation,wave.Error,EOFError,subprocess.SubprocessError) as e:p.exit(2,'peak evidence unavailable: '+type(e).__name__+'\n')
    print(json.dumps(r,sort_keys=True));return 2 if r['matches'] is None else int(not r['matches'])
if __name__=='__main__':raise SystemExit(main())
