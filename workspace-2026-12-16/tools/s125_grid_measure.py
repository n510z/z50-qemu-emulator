"""Normalized row-pattern measurements. Reports scene-confounded evidence, not a sensor diagnosis."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.optimize import minimize_scalar
from PIL import Image, ImageDraw

def fit(profile, period):
    t=np.arange(len(profile),dtype=float)
    window=np.hanning(len(t))
    z=2*np.sum(profile*window*np.exp(-2j*np.pi*t/period))/window.sum()
    return abs(z),float(np.angle(z))

def peak(profile,lo,hi):
    periods=np.arange(lo,hi+0.002,0.01)
    amps=np.array([fit(profile,p)[0] for p in periods])
    k=int(amps.argmax());p=periods[k]
    opt=minimize_scalar(lambda q:-fit(profile,q)[0],bounds=(max(lo,p-.02),min(hi,p+.02)),method='bounded')
    amp,phase=fit(profile,opt.x)
    return {'period_rows':float(opt.x),'amplitude_percent_of_mean_gray':100*float(amp),'phase_rad':phase,
            'search_step_rows':0.01,'peak_at_search_boundary':k in (0,len(periods)-1)}

def measure(path):
    a=np.load(path).astype(float);h,w=a.shape
    y0,y1=h//10,h*9//10
    result={'input':str(path),'size':[w,h],
            'limitations':['Decoded gamma-encoded grayscale, not linear sensor response.',
              'Clips show woven fabric and camera movement. Scene aliasing is a confound.',
              'Same normalized ROI is not proven to cover the same physical scene in FHD and open gate.',
              'Period fit precision is not hardware accuracy or confidence interval.'], 'rois':[]}
    for x0,x1 in ((w//10,w*2//3),(w*3//4,w*9//10)):
        profile=a[y0:y1,x0:x1].mean(axis=1)
        trend=gaussian_filter1d(profile,20,mode='reflect')
        rel=(profile-trend)/np.maximum(trend,1)
        item={'xyxy':[x0,y0,x1,y1],'mean_gray':float(profile.mean()),
              'peak20_40':peak(rel,20,40),'peak6_10':peak(rel,6,10)}
        # Spatial repeatability: scatter reflects scene/systematics, not independent statistical noise.
        strips=[]
        for sx in np.linspace(x0,x1,5).astype(int)[:-1]:
            pr=a[y0:y1,sx:min(x1,sx+max(1,(x1-x0)//4))].mean(axis=1)
            tr=gaussian_filter1d(pr,20,mode='reflect')
            strips.append(peak((pr-tr)/np.maximum(tr,1),26,30))
        item['four_strip_repeatability']=strips
        result['rois'].append(item)
    crop=a[y0:y1,w//10:w*9//10]
    trend=gaussian_filter(crop,20)
    rel=(crop-trend)/np.maximum(trend,1)
    win=np.hanning(rel.shape[0])[:,None]*np.hanning(rel.shape[1])[None,:]
    ft=np.fft.rfft2(rel*win)
    fy=np.fft.fftfreq(rel.shape[0]);fx=np.fft.rfftfreq(rel.shape[1])
    mask=((np.abs(fy[:,None])>1/40)&(np.abs(fy[:,None])<1/20)&(fx[None,:]<.005))
    iy,ix=np.unravel_index(np.argmax(np.where(mask,np.abs(ft),0)),ft.shape)
    result['low_horizontal_frequency_2d_peak']={'fx_cycles_per_pixel':float(fx[ix]),'fy_cycles_per_row':float(fy[iy]),
                                             'period_rows':float(1/abs(fy[iy]))}
    # Frequency-selected illustration; this is intentionally not an ordinary camera frame.
    bands=np.fft.irfft2(np.fft.rfft2(rel)*mask,s=rel.shape)
    pixels=np.uint8(np.clip(128+127*30*bands,0,255))
    im=Image.fromarray(pixels);im.thumbnail((1100,700))
    canvas=Image.new('RGB',(im.width,im.height+48),'white');canvas.paste(im,(0,48))
    ImageDraw.Draw(canvas).text((12,10),'DIAGNOSTIC ONLY: 20-40 row band; relative modulation x30',fill='black')
    stem=path.name.replace('-mean-gray.npy','')
    canvas.save(path.parent/f'{stem}-grid-band-x30.png')
    dest=path.parent/f'{stem}-grid.json';dest.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps({'file':stem,'rois':result['rois'],'2d':result['low_horizontal_frequency_2d_peak']}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('files',nargs='+',type=Path);a=p.parse_args()
    for path in a.files:measure(path)
