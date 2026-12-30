"""Native FFmpeg diagnostic signals: equal integer sample peak, different native peak."""
import json,struct
from loudness_projection import measure
from peak_policy_review import review

def run():
    rows=[]
    for a in (16000,20000,24000,28000):
        for name,pattern in [('phase_zero',(a,0,-a,0)),('quarter',(a,a,-a,-a)),('same_samples_slow',(a,a,a,a,-a,-a,-a,-a))]:
            raw=struct.pack('<'+'h'*len(pattern),*pattern)*(192000//len(pattern))
            m=measure(raw,48000,1,'single');r=review(m,'-1')
            rows.append({'amplitude':a,'pattern':name,'sample_peak':m['sample_peak'],**{k:r[k] for k in ('sample_peak_dbfs','sample_policy','reported_filter_peak_dbtp','reported_filter_policy','matches')}})
    return {'frames_per_case':192000,'sample_rate':48000,'cases':rows,'sample_only_passes':sum(x['sample_policy']=='pass' for x in rows),'paired_policy_passes':sum(x['matches'] is True for x in rows),'not_standard_certification':True}
if __name__=='__main__':print(json.dumps(run(),sort_keys=True,indent=2))
