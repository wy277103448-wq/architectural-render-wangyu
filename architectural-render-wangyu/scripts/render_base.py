"""Blender 4.3+/5.x: render the extracted scene with neutral overcast HDR light."""
import argparse, json, math, sys
from pathlib import Path
import bpy
from mathutils import Matrix,Vector
import numpy as np

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('cache',type=Path)
ap.add_argument('output',type=Path,help='NEW directory for this view')
ap.add_argument('--scene',default='active',help='Use camera from the named saved SU scene, default active')
ap.add_argument('--size',type=int,nargs=2,metavar=('W','H'))
ap.add_argument('--materials',type=Path,help='Optional JSON keyed by material number')
ap.add_argument('--hdri',type=Path,help='Optional overcast panoramic .hdr or .exr')
ap.add_argument('--strength',type=float,default=1)
ap.add_argument('--exposure',type=float,default=.5)
ap.add_argument('--samples',type=int)
ap.add_argument('--cpu',action='store_true')
ap.add_argument('--preview',action='store_true',help='Smaller render, no blend file')
args=ap.parse_args(sys.argv[sys.argv.index('--')+1:])
base=args.cache.resolve()
geo=read(base/'scene.json')
if not geo.get('transforms') or geo.get('version')!=1: ap.error('Invalid or empty scene')
final=not args.preview
folder=args.output.resolve()
overrides=read(args.materials) if args.materials else {}
cams=geo['cameras']
if args.scene not in cams: ap.error(f'Available cameras: {list(cams)}')
camdata=cams[args.scene]
if not camdata.get('saved',True):
    ap.error('Scene does not save its own camera. Use the current saved view or another scene.')
if camdata.get('twopt'):
    ap.error('Two-point perspective requires native SU lens shift. Preserve this view via a native camera export.')
aspect=camdata.get('aspect') or 0
if args.size:
    w,h=args.size
    if h<=0 or w<=0: ap.error('Invalid raster dimensions')
    if aspect>0 and abs(w-h*aspect)>1:
        ap.error('Output would change the saved camera framing. Match the saved aspect ratio.')
elif aspect>0:
    w,h=(4000,round(4000/aspect)) if aspect>=1 else (round(4000*aspect),4000)
else:
    ap.error('No fixed SU aspect ratio. Supply --size W H using the intended SU viewport proportions.')
if min(w,h)<16: ap.error('Invalid raster dimensions')
if args.preview:
    k=min(1,1280/max(w,h))
    w,h=round(w*k),round(h*k)
eye=np.asarray(camdata['eye'])
front=Vector(np.asarray(camdata['target'])-eye)
front.normalize()
right=front.cross(Vector(camdata['up'])).normalized()
R=np.array([right, right.cross(front), front],dtype=float)
ortho=None if camdata['perspective'] else camdata['h']*w/h
if not camdata['perspective'] and not ortho: ap.error('Missing orthographic camera height')
lens=50 if ortho else 18/math.tan(math.radians(camdata['fov'])/2)/(w/h if camdata['isheight'] else 1)
if not (np.isfinite(eye).all() and np.allclose(R@R.T,np.eye(3),atol=1e-4) and np.linalg.det(R)<0 and 1<=lens<=5000):
    ap.error('Invalid camera orientation or focal length')
if args.hdri and (not args.hdri.is_file() or args.hdri.suffix.lower() not in ('.hdr','.exr')):
    ap.error('Supply an overcast .hdr or .exr panorama')
folder.mkdir(parents=True,exist_ok=False)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.name='阴天底图'
sc.render.engine='CYCLES'
sc.cycles.device='CPU'
if not args.cpu:
    prefs=bpy.context.preferences.addons['cycles'].preferences
    for backend in ['OPTIX','CUDA','HIP','METAL','ONEAPI']:
        try:
            prefs.compute_device_type=backend
            prefs.refresh_devices()
            if any(d.type==backend for d in prefs.devices):
                for d in prefs.devices: d.use=d.type==backend
                sc.cycles.device='GPU'
                print('Cycles backend:',backend)
                break
        except (TypeError,ValueError,RuntimeError): continue
sc.cycles.samples=args.samples or (54 if final else 10)
sc.cycles.use_adaptive_sampling=True
sc.cycles.adaptive_threshold=0.013 if final else .045
sc.cycles.adaptive_min_samples=24 if final else 4
sc.cycles.use_denoising=True
sc.cycles.denoiser='OPENIMAGEDENOISE'
sc.cycles.max_bounces=4
sc.cycles.diffuse_bounces=3
sc.cycles.glossy_bounces=2
sc.cycles.transmission_bounces=2
sc.cycles.transparent_max_bounces=8
sc.cycles.sample_clamp_indirect=4
sc.cycles.use_light_tree=False
sc.cycles.seed=17
sc.render.resolution_x=w
sc.render.resolution_y=h
sc.render.resolution_percentage=100
sc.render.film_transparent=False
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGB'
sc.render.image_settings.color_depth='8'
sc.render.image_settings.compression=22
sc.render.filter_size=1.22
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium Low Contrast'
sc.view_settings.gamma=1.025
sc.unit_settings.system='METRIC'
sc.view_settings.exposure=args.exposure
bounds=np.array([t['bounds'] for t in geo['transforms']])
ORI=np.round(np.median((bounds[:,:3]+bounds[:,3:])/2,axis=0))
radius=np.linalg.norm(np.maximum(abs(bounds[:,:3]-eye),abs(bounds[:,3:]-eye)),axis=1).max()
dcam=bpy.data.cameras.new('机位')
cam=bpy.data.objects.new(dcam.name,dcam)
sc.collection.objects.link(cam)
sc.camera=cam
dcam.sensor_fit='HORIZONTAL'
dcam.sensor_width=36
dcam.lens=lens
if ortho:
    dcam.type='ORTHO'
    dcam.ortho_scale=ortho
dcam.clip_start=.025
dcam.clip_end=max(2000,2*radius)
dcam.passepartout_alpha=1
dcam.dof.use_dof=False
cam.location=eye-ORI
cam.rotation_euler=Matrix((R[0],R[1],-R[2])).transposed().to_euler()
world=bpy.data.worlds.new('均匀阴天')
sc.world=world
if bpy.app.version < (5,0,0): world.use_nodes=True
bg=world.node_tree.nodes.get('Background')
env=world.node_tree.nodes.new('ShaderNodeTexEnvironment')
env.location=(-425,280)

def overcast():
    # Uniform in azimuth. The overcast sky's zenith is three times as bright as the horizon.
    # Create a linear floating-point environment inside Blender, without an external download.
    width,height=512,256
    z=np.sin(np.pi*((np.arange(height)+.5)/height-.5))
    lum=.59*(1+2*np.maximum(z,0))
    lum[z<0]=.59+.22*z[z<0]
    px=np.ones((height,width,4),dtype=np.float32)
    px[:,:,:3]=lum[:,None,None]*np.array([.953,.978,1.0])
    light=bpy.data.images.new('Overcast',width=width,height=height,float_buffer=True)
    light.pixels.foreach_set(px.ravel())
    light.file_format='OPEN_EXR'
    light.filepath_raw=str(folder/'overcast.exr')
    light.save()
    return light

def pack(image):
    if final and not image.packed_file:
        image.pack()
        image.filepath='//maps/'+Path(image.filepath).name
    return image
env.image=pack(bpy.data.images.load(str(args.hdri.resolve())) if args.hdri else overcast())
world.node_tree.links.new(env.outputs[0],bg.inputs[0])
bg.inputs[1].default_value=args.strength

def material(i,source):
    name=source.get('name','Default')
    config=overrides.get(str(i),{})
    mat=bpy.data.materials.new(f'{i} · {name}')
    src=np.array((source.get('color') or [205,205,205])[:3],dtype=float)
    translucent=(source.get('opacity') if source.get('opacity') is not None else 1)<.90
    glass=bool(config.get('glass',('玻璃' in name or 'glass' in name.lower() or (translucent and src[2]>=src[0]))))
    grass=('草' in name or 'grass' in name.lower() or (src[1]>1.20*src[0] and src[1]>1.4*src[2]))
    tint=src*.8+src.mean()*.2
    if glass: tint=.36*tint+.64*np.array([143,166,178])
    elif grass: tint=.21*tint+.79*np.array([126,143,109])
    color=np.asarray(config.get('rgb',np.clip(tint,55,232)),dtype=float)/255
    c=[*np.where(color>.04045,((color+.055)/1.055)**2.4,color/12.92),1.]
    mat.diffuse_color=c
    if bpy.app.version < (5,0,0): mat.use_nodes=True
    nt=mat.node_tree
    node=nt.nodes.new
    link=nt.links.new
    b=nt.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=c
    b.inputs['Roughness'].default_value=.36 if glass else .73
    b.inputs['Specular IOR Level'].default_value=.46 if glass else .16
    if glass:
        b.inputs['Emission Color'].default_value=c
        b.inputs['Emission Strength'].default_value=.065
    trans=config.get('transparency',.27 if glass else 0.)
    if trans:
        mix=node('ShaderNodeMixShader')
        tr=node('ShaderNodeBsdfTransparent')
        out=nt.nodes.get('Material Output')
        mix.location=(360,200);tr.location=(10,460);out.location=(600,200)
        link(b.outputs[0],mix.inputs[1]);link(tr.outputs[0],mix.inputs[2])
        mix.inputs[0].default_value=trans
        link(mix.outputs[0],out.inputs[0])
    weight=config.get('texture',.06 if grass else .37)
    if weight and source.get('map'):
        tex=node('ShaderNodeTexImage')
        tex.location=(-655,260)
        image_path=base/Path(source['map']).name
        tex.image=pack(bpy.data.images.load(str(image_path)))
        mix=node('ShaderNodeMixRGB')
        mix.location=(-285,180)
        mix.inputs[0].default_value=weight
        mix.inputs[1].default_value=c
        link(tex.outputs['Color'],mix.inputs[2])
        link(mix.outputs[0],b.inputs['Base Color'])
    return mat

mats={i:material(i,v) for i,v in enumerate(geo['materials'])}
mats[-1]=material(-1,{})
cache={}
def readmesh(key,parent,shear):
    with np.load(base/f'{int(key)}.npz',allow_pickle=False) as f:
        p=f['points'];ids=f['mats'].astype(np.int32)
        stq=f['stq'] if 'stq' in f else None
    ids[ids==-1]=parent
    ctr=.5*(p.min(0)+p.max(0))
    co=np.ascontiguousarray((p-ctr)*.0254,dtype=np.float32)
    if shear is not None: co=np.ascontiguousarray(co@shear.T,dtype=np.float32)
    pv,idx=np.unique(co,axis=0,return_inverse=True)
    idx=idx.reshape(-1,3)
    valid=(idx[:,0]!=idx[:,1])&(idx[:,1]!=idx[:,2])&(idx[:,2]!=idx[:,0])
    idx=idx[valid];ids=ids[valid]
    uni,ma=np.unique(ids,return_inverse=True)
    count=len(ids)
    mesh=bpy.data.meshes.new('SKP_%04d'%key)
    for m in uni:mesh.materials.append(mats[int(m)])
    mesh.vertices.add(len(pv))
    mesh.vertices.foreach_set('co',np.ascontiguousarray(pv,dtype=np.float32).ravel())
    mesh.loops.add(3*count)
    mesh.loops.foreach_set('vertex_index',np.ascontiguousarray(idx,dtype=np.int32).ravel())
    mesh.polygons.add(count)
    mesh.polygons.foreach_set('loop_start', np.arange(0,3*count,3,dtype=np.int32))
    mesh.polygons.foreach_set('material_index', np.ascontiguousarray(ma,dtype=np.int32).ravel())
    mesh.update(calc_edges=True)
    if stq is not None:
        xy=stq[:,:2]/np.where(stq[:,2:]==0,1,stq[:,2:])
        uvs=np.ascontiguousarray(xy.reshape(-1,3,2)[valid],dtype=np.float32)
        layer=mesh.uv_layers.new(name='SKP')
        layer.uv.foreach_set('vector',uvs.ravel())
    return mesh,ctr

groups={}
for j,t in enumerate(geo['transforms']):
    T=np.array(t['transform'],dtype=float)
    a=T[:3,:3]
    # Blender objects decompose transforms. Bake shear when nonuniform parent scales introduce it.
    norm=a/np.maximum(np.linalg.norm(a,axis=0,keepdims=True),1e-12)
    shear=None if np.allclose(norm.T@norm,np.eye(3),atol=1e-5) else a.copy()
    key=(t['key'],t['parent'],None if shear is None else j)
    if key not in cache:cache[key]=readmesh(key[0],key[1],shear)
    mesh,ctr=cache[key]
    obj=bpy.data.objects.new('%04d · %s'%(j,t['label']),mesh)
    T[:3,3]=(a@ctr+T[:3,3])*.0254-ORI
    if shear is not None:T[:3,:3]=np.eye(3)
    obj.matrix_world=Matrix(T.tolist())
    tag=t['layer'] or 'SketchUp'
    if tag not in groups:
        groups[tag]=bpy.data.collections.new(tag)
        sc.collection.children.link(groups[tag])
    groups[tag].objects.link(obj)
bpy.context.view_layer.update()
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            s=area.spaces.active
            s.clip_end=dcam.clip_end
            s.clip_start=dcam.clip_start
            s.overlay.show_overlays=False
            s.shading.color_type='MATERIAL'
            s.region_3d.view_perspective='CAMERA'
            s.region_3d.view_camera_zoom=0
sc['SketchUp']=geo['source']
sc['OriginMetres']=ORI.tolist()
sc['Environment']=args.hdri.name if args.hdri else 'Procedural overcast EXR'
sc.render.filepath=str(folder/'preview.png')
if final:
    sc.render.filepath='//base.png'
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'base.blend'),compress=True,relative_remap=False)
print('Render:',sc.render.filepath,w,h,'lens',lens,'meshes',len(cache),flush=True)
bpy.ops.render.render(write_still=True)
info=dict(source=geo['source'],scene=args.scene,environment=sc['Environment'],width=w,height=h,origin=ORI.tolist(),
          lens=lens,pos=eye.tolist(),R=R.tolist(),ortho=ortho,materials=overrides,
          exposure=args.exposure,strength=args.strength,samples=sc.cycles.samples)
(folder/'view.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),'utf8')
