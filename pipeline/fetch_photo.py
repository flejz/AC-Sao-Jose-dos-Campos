"""Satellite photo of the whole map (INPE, CBERS-4A, 2 m, CC BY 4.0), only for overlay.py. One request at a time, or the server blocks. Usage: python pipeline/fetch_photo.py BUILD_DIR DATA_DIR"""
import os,sys,pickle,time
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',GDAL_HTTP_USERAGENT='map-research/1.0',GDAL_HTTP_TIMEOUT='240',GDAL_HTTP_MAX_RETRY='8',GDAL_HTTP_RETRY_DELAY='15',GDAL_HTTP_MULTIRANGE='SINGLE_GET',CPL_VSIL_CURL_CHUNK_SIZE='1048576',GDAL_CACHEMAX='256')
import numpy as np,rasterio,network,heights
from rasterio.warp import transform_bounds; from rasterio.windows import from_bounds,Window
n=pickle.load(open(sys.argv[1]+'/heights.pkl','rb')); X=np.vstack([c['xz'] for c in n['chains']]); lo,hi=X.min(0)-1200,X.max(0)+1200; print('map box',lo,hi)
T=sys.argv[2]+'/'
for d,p in (('20251112_201_142','201/142/2025/11'),('20230724_202_142','202/142/2023/7')):
    o=f'{T}inpe_{d}.tif'
    if os.path.exists(o): continue
    with rasterio.open(f'/vsicurl/https://data.inpe.br/bdc/data/CB4A-WPM-PCA-FUSED/v001/{p}/CBERS4A_WPM_PCA_RGB321_{d}.tif') as s:
        w=from_bounds(*transform_bounds(network._TM.target_crs,s.crs,lo[0],-hi[1],hi[0],-lo[1]),s.transform).round_offsets().round_lengths(); w=w.intersection(Window(0,0,s.width,s.height)); print(d,w,s.block_shapes[0],s.compression,flush=True)
        m=dict(driver='GTiff',width=int(w.width),height=int(w.height),count=3,dtype='uint8',crs=s.crs,transform=s.window_transform(w),compress='deflate',tiled=True)
        with rasterio.open(o+'.part.tif','w',**m) as q:
            for r in range(0,int(w.height),512):
                h=min(512,int(w.height)-r); v=Window(w.col_off,w.row_off+r,w.width,h)
                for t in range(12):
                    try: a=s.read([1,2,3],window=v); break
                    except Exception as e: print('wait',repr(e)[:80],flush=True); time.sleep(30*(t+1))
                else: sys.exit('gave up')
                q.write(a,window=Window(0,r,w.width,h)); time.sleep(.5)
                if r%5120==0: print(r,'/',int(w.height),flush=True)
    os.rename(o+'.part.tif',o); print('done',o,os.path.getsize(o)//10**6,'MB',flush=True)
