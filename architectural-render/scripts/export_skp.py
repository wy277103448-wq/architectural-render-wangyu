"""Read a SketchUp model using the installed Windows SDK in a separate process."""
import argparse, ctypes as c, json, os, sys, time
from pathlib import Path
import numpy as np

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('model',type=Path)
ap.add_argument('cache',type=Path,help='Create a NEW directory with the extracted scene')
ap.add_argument('--dll',type=Path,help='Path to installed SketchUpAPI.dll')
ap.add_argument('--geometry-only',action='store_true',help='Skip embedded image maps, keep basic colors')
args=ap.parse_args()
source=args.model.resolve(strict=True)
if os.name!='nt' or c.sizeof(c.c_void_p)!=8:
    ap.error('Use a Windows x64 Python with NumPy and an installed SketchUp API.')
if source.suffix.lower()!='.skp': ap.error('Expected a .skp file')
if not args.dll:
    folder=Path(os.environ['ProgramFiles'])/'SketchUp'
    args.dll=next(iter(sorted(folder.glob('SketchUp */SketchUpAPI.dll'),reverse=True)),None)
if not args.dll or not args.dll.is_file(): ap.error('SketchUpAPI.dll was not found. Use --dll.')
dll=args.dll.resolve()
dll_scope=os.add_dll_directory(str(dll.parent))
su=c.CDLL(str(dll))
ref, num, dbl, boolean, addr = c.c_void_p, c.c_size_t, c.c_double, c.c_bool, c.byref
vec, bbox, mat4 = dbl*3, dbl*6, dbl*16
for name in ['Group','ComponentInstance','Face']:
    getattr(su, 'SU'+name+'ToDrawingElement').restype = ref

def get(fn,p,typ=ref,default=None):
    v=typ()
    return default if fn(p,addr(v)) else v.value

def refs(p,typ,what):
    k=get(getattr(su,typ+'GetNum'+what),p,num,0)
    if not k: return []
    out=(ref*k)()
    n=num()
    code=getattr(su,typ+'Get'+what)(p,num(k),out,addr(n))
    if code: raise ValueError((what,code))
    return [ref(o) for o in out[:n.value]]

def getstr(p,fn):
    s=ref()
    su.SUStringCreate(addr(s))
    try:
        if fn(p,addr(s)): return ''
        n=get(su.SUStringGetUTF8Length,s,num,0)+1
        buf=c.create_string_buffer(n)
        done=num()
        su.SUStringGetUTF8(s,num(n),buf,addr(done))
        return buf.value.decode('utf8','replace')
    finally:
        su.SUStringRelease(addr(s))

def getbox(p,fn):
    b=bbox()
    if fn(p,addr(b)): return []
    return [round(v*.0254,4) for v in b]

def camera_info(camera):
    p,t,u=vec(),vec(),vec()
    if su.SUCameraGetOrientation(camera,p,t,u):
        raise ValueError('Could not read SketchUp camera orientation')
    return dict(eye=[x*.0254 for x in p],target=[x*.0254 for x in t],up=list(u),
        perspective=get(su.SUCameraGetPerspective,camera,boolean),isheight=get(su.SUCameraGetFOVIsHeight,camera,boolean),
        aspect=get(su.SUCameraGetAspectRatio,camera,dbl),fov=get(su.SUCameraGetPerspectiveFrustumFOV,camera,dbl),
        h=get(su.SUCameraGetOrthographicFrustumHeight,camera,dbl,0)*.0254,twopt=get(su.SUCameraGet2D,camera,boolean))

def materialinfo(m):
    color=(c.c_ubyte*4)()
    ok=su.SUMaterialGetColor(m,color)
    return dict(name=getstr(m,su.SUMaterialGetName),color=list(color) if not ok else None,opacity=get(su.SUMaterialGetOpacity,m,dbl),type=get(su.SUMaterialGetType,m,c.c_int))


def visible(e):
    if get(su.SUDrawingElementGetHidden,e,boolean): return False
    layer=get(su.SUDrawingElementGetLayer,e)
    return not layer or layers.get(layer,True)

def capture(i,m):
    if args.geometry_only: return
    t=ref(get(su.SUMaterialGetTexture,m))
    if not t.value: return
    suffix=Path(getstr(t,su.SUTextureGetFileName)).suffix.lower()
    if suffix not in {'.jpg','.jpeg','.png','.tif','.tiff','.bmp'}: suffix='.png'
    dst=outdir/f'm{i}{suffix}'
    if su.SUTextureWriteToFile(t,str(dst).encode()) or not dst.is_file():
        warnings.append(f'Could not export embedded image for material {i}')
        return
    materials_info[i]['map']=dst.name
    to_capture.add(i)

start=time.monotonic()
warnings=[]
bad_uv=set()
su.SUInitialize()
model=ref()
code=su.SUModelCreateFromFile(addr(model),str(source).encode('utf8'))
if code:
    su.SUTerminate()
    raise SystemExit(f'Cannot read {source.name}, SDK status {code}. Check SketchUp/API file version.')
root=ref(get(su.SUModelGetEntities,model))
outdir=args.cache.resolve()
outdir.mkdir(parents=True,exist_ok=False)
layers={x.value:get(su.SULayerGetVisibility,x,boolean,True) for x in refs(model,'SUModel','Layers')}
materials=refs(model,'SUModel','Materials')
mat_id={m.value:i for i,m in enumerate(materials)}
materials_info=[materialinfo(m) for m in materials]
def get_mat(p,fn=su.SUDrawingElementGetMaterial):
    v=get(fn,p)
    if not v: return -1
    if v not in mat_id:
        mat_id[v]=len(materials_info)
        materials_info.append(materialinfo(ref(v)))
        capture(mat_id[v],ref(v))
    return mat_id[v]

def mesh_from_su(entities):
    faces=refs(entities,'SUEntities','Faces')
    if not faces: return None
    ptrs,ids,uv=[],[],[]
    nout=num()
    skip=0
    for face in faces:
        e=ref(su.SUFaceToDrawingElement(face))
        if not visible(e): continue
        mesh=ref()
        if su.SUMeshHelperCreate(addr(mesh),face):
            skip+=1
            continue
        nv=get(su.SUMeshHelperGetNumVertices,mesh,num,0)
        ni=get(su.SUMeshHelperGetNumTriangles,mesh,num,0)*3
        if nv and ni:
            verts=(dbl*(3*nv))()
            idx=(num*ni)()
            vcode=su.SUMeshHelperGetVertices(mesh,num(nv),verts,addr(nout))
            icode=su.SUMeshHelperGetVertexIndices(mesh,num(ni),idx,addr(nout))
            if vcode or icode: raise ValueError((vcode,icode))
            m=get_mat(face,su.SUFaceGetFrontMaterial)
            back=m==-1
            if back: m=get_mat(face,su.SUFaceGetBackMaterial)
            get_tex=su.SUMeshHelperGetBackSTQCoords if back else su.SUMeshHelperGetFrontSTQCoords
            if m in to_capture or m == -1:
                stq=(dbl*(3*nv))()
                err=get_tex(mesh,num(nv),stq,addr(nout))
                if err: bad_uv.add(m)
                coord=np.frombuffer(stq,dtype=np.float64).reshape((-1,3))
                uv.extend(coord[np.frombuffer(idx,dtype=np.uint64)].tolist())
            else:
                uv.extend([[0,0,1]]*ni)
            if nv<=20:
                xyz=list(verts)
                for i in idx:
                    a=i*3
                    ptrs.extend(xyz[a:a+3])
            else:
                xyz=np.frombuffer(verts,dtype=np.float64).reshape((-1,3))
                ptrs.extend(xyz[np.frombuffer(idx,dtype=np.uint64)].ravel().tolist())
            ids.extend([m]*(ni//3))
        su.SUMeshHelperRelease(addr(mesh))
    if skip:
        warnings.append(f'{skip} faces could not be triangulated')
    if not ids: return None
    return np.array(ptrs,dtype=np.float64).reshape((-1,3)),np.array(ids,dtype=np.int32),np.array(uv,dtype=np.float64)


to_capture=set()
for mid,m in enumerate(materials): capture(mid,m)
cameras={'active':camera_info(ref(get(su.SUModelGetCamera,model)))}
for i,s in enumerate(refs(model,'SUModel','Scenes')):
    cam=ref(get(su.SUSceneGetCamera,s))
    if cam.value:
        name=getstr(s,su.SUSceneGetName) or f'scene_{i}'
        if name in cameras: name=f'{name}_{i}'
        cameras[name]=camera_info(cam)
        cameras[name]['saved']=get(su.SUSceneGetUseCamera,s,boolean,True)
cache={}
transforms=[]
total=0
def visit(entities,world,parent=-1,label='Model',layer='',stack=()):
    global total
    k=entities.value
    if k in stack: raise ValueError('Recursive component detected')
    if k not in cache:
        mesh=mesh_from_su(entities)
        tag=len(cache)
        cache[k]=None
        if mesh is not None:
            points,mids,stq=mesh
            data=dict(points=points,mats=mids)
            if np.any(stq[:,:2]!=0): data['stq']=stq
            np.savez(outdir/f'{tag}.npz',**data)
            # Transform a local eight-corner box for nested groups and repeated instances.
            lo,hi=points.min(0),points.max(0)
            corners=np.asarray(np.meshgrid(*zip(lo,hi))).reshape(3,-1).T
            cache[k]=(tag,len(mids),corners)
    if cache[k] is not None:
        tag,count,corners=cache[k]
        total+=count
        box=(corners@world[:3,:3].T+world[:3,3])*.0254
        bounds=np.round(np.r_[box.min(0),box.max(0)],5).tolist()
        transforms.append(dict(key=tag,ntri=count,label=label,layer=layer,bounds=bounds,
                               parent=parent,transform=world.tolist()))
    for what,kind in [('Groups','Group'),('Instances','ComponentInstance')]:
        typ='SU'+kind
        for ob in refs(entities,'SUEntities',what):
            e=ref(getattr(su,typ+'ToDrawingElement')(ob))
            if not visible(e): continue
            m=get_mat(e)
            if m<0: m=parent
            tr=mat4()
            if getattr(su,typ+'GetTransform')(ob,tr): raise RuntimeError(kind)
            t=np.array(tr).reshape(4,4).T
            if not t[3,3]: raise ValueError('Invalid homogeneous transform')
            definition=ref(get(getattr(su,typ+'GetDefinition'),ob))
            ent=ref(get(su.SUComponentDefinitionGetEntities,definition))
            subname=getstr(ob,getattr(su,typ+'GetName')) or getstr(definition,su.SUComponentDefinitionGetName)
            lay=ref(get(su.SUDrawingElementGetLayer,e))
            visit(ent,world@(t/t[3,3]),m,subname,getstr(lay,su.SULayerGetName) if lay.value else layer,stack+(k,))
try:
    visit(root,np.eye(4))
    if not transforms: raise ValueError('No visible faces in model')
    if bad_uv: warnings.append(f'Check texture coordinates for materials {sorted(bad_uv)}')
    scene=dict(version=1,source=source.name,api=dll.parent.name,cameras=cameras,
               bounds=getbox(root,su.SUEntitiesGetBoundingBox),materials=materials_info,
               transforms=transforms,warnings=warnings)
    for name,payload in [('scene.json',scene),('cameras.json',cameras),('materials.json',materials_info)]:
        (outdir/name).write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False,indent=None if name=='scene.json' else 2),'utf8')
    print('Cameras:',list(cameras),'objects:',len(transforms),'triangles:',total,'maps:',len(to_capture))
    print('Warnings:',warnings[:8],'elapsed:',round(time.monotonic()-start,1),'s')
finally:
    su.SUModelRelease(addr(model))
    su.SUTerminate()
