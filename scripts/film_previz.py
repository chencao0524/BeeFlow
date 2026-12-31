"""Render a trusted single-camera shot from a local Blender file in a fresh process.

Planner uses stdlib and ffmpeg. Only the --python entry point imports bpy.
The .blend is never saved. The render is a motion study, not a master.
"""
from pathlib import Path
import argparse
import json
import math
import os
import subprocess as sp
import sys


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError('需要正整数')
    return n


def args(group):
    p = group.add_parser('previz', help='本机 Blender 单镜头动作预演，指定 --run 才渲染')
    p.add_argument('batch')
    p.add_argument('blend', help='批次内自有、可信、资源完整的 .blend 工程')
    p.add_argument('--start', type=int, required=True, help='工程首帧编号，含此格')
    p.add_argument('--frames', type=positive, required=True, help='整段帧数')
    p.add_argument('--fps', type=positive, default=24)
    p.add_argument('--width', type=positive, default=512)
    p.add_argument('--height', type=positive, default=288)
    p.add_argument('--samples', type=positive, default=3)
    p.add_argument('--threads', type=positive, default=4)
    p.add_argument('--first-scale', type=positive, help='另拍首图，宽高按此整数倍放大')
    p.add_argument('--first-samples', type=positive, default=24)
    p.add_argument('--layer', action='store_true', help='透明前景，合成后才能用作动作底片')
    p.add_argument('--run', help='使用全新目录')
    p.set_defaults(run_previz=execute)
    q = group.add_parser('camera-check', help='离线逐帧核对两次预演的机位与镜头参数')
    q.add_argument('batch')
    q.add_argument('before', help='原预演编号')
    q.add_argument('after', help='候选预演编号')
    q.add_argument('--right', type=float, default=0., help='预期沿原相机右轴平移的场景距离，向左为负')
    q.add_argument('--shift-x', type=float, default=0., help='预期水平镜头偏移增量，默认零')
    q.set_defaults(run_previz=camera_check)


def camera_check(a, base, inside, token):
    """Compare the recorded transforms, never the directory or camera names."""
    from film_guide import check, digest

    def read(name):
        folder = inside(base, 'artifacts/runs/'+token(name))
        receipt = json.loads(inside(folder,'receipt.json').read_text())
        meta, track = (inside(folder,p) for p in ('scene.json','camera.json'))
        check(receipt['scene_sha']==digest(meta) and receipt['camera_sha']==digest(track),
              '机位或场景记录有变动 '+name)
        scene, camera = json.loads(meta.read_text()), json.loads(track.read_text())
        check(scene['schema']=='beeflow.previz/1' and receipt['online'] is False,
              '需要本机预演记录 '+name)
        video = inside(base, receipt['file'])
        check(video.parent==folder and digest(video)==receipt['sha256'],'预演底片有变动 '+name)
        check(scene['frames']>1 and len(camera['frames'])==scene['frames'] and
              all(row['frame']==i+scene['start'] for i,row in enumerate(camera['frames'])),
              '逐帧机位记录不完整 '+name)
        return scene, camera, receipt['camera_sha']

    check(all(math.isfinite(x) for x in (a.right,a.shift_x)), '相机偏移量须为有限数值')
    x, src, hx = read(a.before)
    y, dst, hy = read(a.after)
    check(all(x[k]==y[k] for k in ('fps','start','frames')) and x['width']*y['height']==y['width']*x['height'],
          '起止帧、帧率或画幅比例不匹配')
    version = src.get('schema','beeflow.camera/1')
    check(version==dst.get('schema','beeflow.camera/1') and version in ('beeflow.camera/1','beeflow.camera/2'),
          '机位记录版本不一致，请用同版工具对照')
    tolerance = 1e-5
    diff = {}
    def compare(key,lhs,rhs,frame):
        if isinstance(lhs,list) and isinstance(rhs,list) and len(lhs)==len(rhs):
            for j,(u,v) in enumerate(zip(lhs,rhs)):
                compare(key+'['+str(j)+']',u,v,frame)
            return
        if type(lhs) in (int,float) and type(rhs) in (int,float):
            check(math.isfinite(lhs) and math.isfinite(rhs), '相机参数不是有限数值 '+key)
            if abs(lhs-rhs)<=tolerance:
                return
        elif type(lhs)==type(rhs) and lhs==rhs:
            return
        row = diff.setdefault(key,dict(first=frame,expected=lhs,actual=rhs,count=0))
        row['count']+=1

    for ref, new in zip(src['frames'],dst['frames']):
        frame=ref['frame']
        for item in (ref,new):
            matrix=item['world']
            check(len(matrix)==4 and all(isinstance(v,list) and len(v)==4 for v in matrix)
                  and len(item['shift'])==2,'相机矩阵或偏移长度不符')
        # Blender stores the camera's local right axis in the first column.
        axis=[row[0] for row in ref['world'][:3]]
        size=math.sqrt(sum(k*k for k in axis))
        check(size>1e-8 and math.isfinite(size), '原相机右轴无效')
        expected=[list(v) for v in ref['world']]
        for j in range(3):
            expected[j][3]+=a.right*axis[j]/size
        compare('world',expected,new['world'],frame)
        compare('shift_x',ref['shift'][0]+a.shift_x,new['shift'][0],frame)
        compare('shift_y',ref['shift'][1],new['shift'][1],frame)
        fields=['lens','type','ortho','focus']
        if version=='beeflow.camera/2':
            fields+=['sensor','clip','aperture','focus_target']
        for k in fields:
            compare(k,ref[k],new[k],frame)
    report=dict(schema=version, matches=not diff, frames=x['frames'], fps=x['fps'],
                before=a.before,after=a.after, camera_sha=[hx,hy],right=a.right,
                shift_x=a.shift_x,tolerance=tolerance,differences=diff,
                scope='仅比较记录的机位，不核对模型、动作和像素。')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
    if diff:
        raise SystemExit(1)


def execute(a, base, inside, token):
    from film_guide import save, digest, media, check
    src = inside(base, a.blend)
    check(src.suffix.lower()=='.blend' and src.is_file(), '请指定 .blend 工程')
    check(a.frames > 1 and min(a.width, a.height) >= 4, '请给出完整的多帧镜头')
    plan = {k:getattr(a,k) for k in ('blend', 'start', 'frames', 'fps', 'width', 'height',
                                     'samples', 'threads', 'layer', 'first_scale', 'first_samples')}
    plan.update(source_sha=digest(src), adapter_sha=digest(Path(__file__)), online=False,
                schema='beeflow.previz/1')
    if not a.run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    blender = Path(os.environ.get('BEEFLOW_BLENDER','/Applications/Blender.app/Contents/MacOS/Blender'))
    check(blender.is_absolute() and blender.is_file(), '请配置本机 BEEFLOW_BLENDER')
    dest = inside(base,'artifacts/runs/'+token(a.run))
    dest.mkdir(parents=True, exist_ok=False)
    path = dest/'scene.json'
    save(path,plan)
    cmd = [str(blender), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', str(src), '--threads', str(a.threads),
           '--python-exit-code', '3', '--python', str(Path(__file__).resolve()), '--', str(path)]
    with (dest/'render.log').open('x') as log:
        r = sp.run(cmd, stdin=sp.DEVNULL, stdout=log, stderr=sp.STDOUT, cwd=base)
    check(digest(src)==plan['source_sha'], '运行中工程发生变化，保留现场')
    check(r.returncode==0, 'Blender 未完成，见 '+str((dest/'render.log').relative_to(base)))
    camera = json.loads((dest/'camera.json').read_text())
    check(len(camera['frames']) == a.frames, '镜头记录不全')
    out = dest/('layer.mkv' if a.layer else 'motion.mkv')
    # Number the extracted frames from zero, even if the shot starts at 678.
    sp.run(['ffmpeg','-nostdin','-v','error','-n','-framerate',str(a.fps),'-start_number','0',
            '-i',str(dest/'frames/%06d.png'),'-an','-threads',str(a.threads),
            '-pix_fmt','bgra' if a.layer else 'bgr0','-c:v','ffv1','-level','3',str(out)],check=True)
    probe = media(out,'layer' if a.layer else 'motion')
    check((probe['width'],probe['height'],probe['count'])==(a.width,a.height,a.frames)
          and probe['fps']==str(a.fps)+'/1', '底片读回规格不符')
    data = dict(status='layer-needs-compositing' if a.layer else 'preview-unreviewed',
                file=str(out.relative_to(base)), sha256=digest(out), observed=probe,
                scene_sha=digest(path), camera_sha=digest(dest/'camera.json'), online=False)
    if a.first_scale:
        key = dest/'first.png'
        info = media(key,'first')
        check((info['width'],info['height'])==(a.width*a.first_scale,a.height*a.first_scale),
              '首帧规格不符')
        data['first'] = dict(path=str(key.relative_to(base)),sha256=digest(key))
    save(dest/'receipt.json',data)
    print(json.dumps(data,ensure_ascii=False))


def render(path):
    import bpy
    from math import isclose
    opts = json.loads(path.read_text())
    dest = path.parent
    src = dest.parents[2]/opts['blend']
    scene = bpy.context.scene
    if not bpy.app.background or Path(bpy.data.filepath).resolve()!=src or not scene.camera:
        raise ValueError('未能在后台打开指定的单机位场景')
    start = opts['start']
    end = start+opts['frames']-1
    r = scene.render
    if not (scene.frame_start<=start<end<=scene.frame_end):
        raise ValueError('所选动作越过工程时间线')
    if not isclose(r.fps/r.fps_base,opts['fps']):
        raise ValueError('帧率与工程不同')
    if not (isclose(r.pixel_aspect_x,r.pixel_aspect_y)
            and r.resolution_x * opts['height']==r.resolution_y * opts['width']):
        raise ValueError('需要方形像素与相同宽高比')
    if r.use_border or r.use_multiview:
        raise ValueError('请先核实裁剪或多视角工程')
    cam = scene.camera
    # Geometry pass. Skip multi-scene edits, audio and file-output compositor nodes.
    r.use_sequencer = False
    r.use_compositing = False
    r.engine = 'CYCLES'
    r.threads_mode = 'FIXED'
    r.threads = opts['threads']
    scene.cycles.device = 'CPU'
    scene.cycles.use_adaptive_sampling = False
    r.resolution_percentage = 100
    r.use_persistent_data = True
    r.film_transparent = opts['layer']
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA' if opts['layer'] else 'RGB'
    r.image_settings.color_depth = '8'
    (dest/'frames').mkdir()
    shots = []

    def expose(frame, scale, samples, output):
        scene.frame_set(frame)
        if scene.camera!=cam:
            raise ValueError('预演出现切换相机，分镜头处理')
        graph = bpy.context.evaluated_depsgraph_get()
        actual = cam.evaluated_get(graph)
        data = actual.data
        dof = data.dof
        focus_pos = []
        if dof.focus_object:
            target = dof.focus_object.evaluated_get(graph)
            bone = target.pose.bones.get(dof.focus_subtarget) if target.pose and dof.focus_subtarget else None
            focus_pos = list(target.matrix_world @ bone.head if bone else target.matrix_world.translation)
        pos = dict(frame=frame,world=[list(row) for row in actual.matrix_world],
                   type=data.type,lens=data.lens,shift=[data.shift_x,data.shift_y],
                   ortho=data.ortho_scale,focus=dof.focus_distance,focus_target=focus_pos,
                   sensor=[data.sensor_fit,data.sensor_width,data.sensor_height],
                   clip=[data.clip_start,data.clip_end],
                   aperture=[dof.use_dof,dof.aperture_fstop,dof.aperture_blades,
                             dof.aperture_rotation,dof.aperture_ratio])
        r.resolution_x = scale*opts['width']
        r.resolution_y = scale*opts['height']
        scene.cycles.samples = samples
        r.filepath = str(output)
        if output.exists() or 'FINISHED' not in bpy.ops.render.render(write_still=True):
            raise ValueError('渲染失败或输出已存在')
        return pos

    for i in range(opts['frames']):
        shots.append(expose(start+i,1,opts['samples'],dest/('frames/%06d.png'%i)))
    if opts['first_scale']:
        first = expose(start,opts['first_scale'],opts['first_samples'],dest/'first.png')
        if first!=shots[0]:
            raise ValueError('高清首帧与预演相机不同')
    with (dest/'camera.json').open('x') as stream:
        json.dump(dict(schema='beeflow.camera/2',blender=bpy.app.version_string,
                       name=cam.name,frames=shots),stream,indent=1)


if __name__=='__main__':
    render(Path(sys.argv[sys.argv.index('--')+1]))

