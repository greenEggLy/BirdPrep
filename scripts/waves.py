"""Calculate amplitude envelopes for the two offline audio players."""
import array, json, shutil, subprocess
from pathlib import Path
from sources import RUNTIME
def waveform(file):
    if not shutil.which('ffmpeg'):return []
    try:
        out=subprocess.run(['ffmpeg','-v','error','-i',str(file),'-vn','-ar','16000','-ac','1','-f','s16le','-'],capture_output=True,timeout=40,check=True,**RUNTIME)
        samples=array.array('h',out.stdout)
        n=len(samples)
        if n<84:return []
        peaks=[]
        for i in range(84):
            s=samples[n*i//84:n*(i+1)//84]
            peaks.append(max(max(s),abs(min(s))))
        peak=max(1,max(peaks))
        return [max(2,round(100*(v/peak)**.64)) for v in peaks]
    except (OSError,subprocess.SubprocessError):return []

def attach(data,root,cache):
    path=cache/'waves.json'
    waves=json.loads(path.read_text()) if path.exists() else {}
    for d in data['details'].values():
        for audio in d['sounds']:
            key=audio['file']
            if key not in waves:
                waves[key]=waveform(root/key)
            audio['wave']=waves[key]
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(waves))
    tmp.replace(path)
