"""Multi-robot MuJoCo viewer for the Daruma Bot PPO policy."""
import argparse, copy, tempfile, time
import xml.etree.ElementTree as ET
from pathlib import Path
import mujoco, mujoco.viewer, numpy as np, torch
from eval import load_policy
from simulation import BASE_DIR

def make_xml(n):
    root=ET.parse(BASE_DIR/'robo1.xml').getroot()
    world,assets,sensors,acts=(root.find(x) for x in ('worldbody','asset','sensor','actuator'))
    body=world.find("body[@name='foot']")
    body.find('joint').set('name','free')
    asset_templates=list(assets); sensor_templates=list(sensors); actuator_templates=list(acts)
    for node in body.iter():
        if node.get('name'): node.set('name','bot0_'+node.get('name'))
        if node.get('mesh'): node.set('mesh','bot0_'+node.get('mesh'))
    for node in asset_templates: node.set('name','bot0_'+node.get('name'))
    for node in sensor_templates:
        node.set('name','bot0_'+node.get('name'))
        if node.get('site'): node.set('site','bot0_'+node.get('site'))
    for node in actuator_templates:
        node.set('name','bot0_'+node.get('name')); node.set('joint','bot0_'+node.get('joint'))
    cols=int(np.ceil(np.sqrt(n))); rows=int(np.ceil(n/cols)); gap=.42
    for i in range(n):
        prefix=f'bot{i}_'; dx=(i%cols-(cols-1)/2)*gap; dy=(i//cols-(rows-1)/2)*gap
        if i==0: robot=body
        else:
            robot=copy.deepcopy(body)
            for node in robot.iter():
                if node.get('name'): node.set('name',prefix+node.get('name'))
                if node.get('mesh'): node.set('mesh',prefix+node.get('mesh'))
            world.append(robot)
            for x in asset_templates:
                y=copy.deepcopy(x); y.set('name',prefix+y.get('name')); assets.append(y)
            for x in sensor_templates:
                y=copy.deepcopy(x); y.set('name',prefix+y.get('name'))
                if y.get('site'): y.set('site',prefix+y.get('site'))
                sensors.append(y)
            for x in actuator_templates:
                y=copy.deepcopy(x); y.set('name',prefix+y.get('name')); y.set('joint',prefix+y.get('joint')); acts.append(y)
        robot.set('pos',f'{dx} {dy} 0')
    return ET.tostring(root,encoding='unicode')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',type=Path); p.add_argument('vecnormalize',nargs='?',type=Path)
    p.add_argument('--robots',type=int,default=4); p.add_argument('--seed',type=int,default=0)
    args=p.parse_args()
    if not 1<=args.robots<=12: p.error('--robots must be from 1 to 12')
    torch.set_num_threads(1); policy,norm=load_policy(args.model,args.vecnormalize); temp=None
    try:
        with tempfile.NamedTemporaryFile('w',suffix='.xml',delete=False,encoding='utf-8',dir=BASE_DIR) as f:
            f.write(make_xml(args.robots)); temp=Path(f.name)
        model=mujoco.MjModel.from_xml_path(str(temp)); data=mujoco.MjData(model)
        rng=np.random.default_rng(args.seed); qadr=[]; dofadr=[]; bodyids=[]; actids=[]
        for i in range(args.robots):
            pre=('bot0_' if i==0 else f'bot{i}_bot0_'); jid=mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_JOINT,pre+'free')
            qadr.append(int(model.jnt_qposadr[jid])); dofadr.append(int(model.jnt_dofadr[jid]))
            bodyids.append(mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_BODY,pre+'foot'))
            actids.append([mujoco.mj_name2id(model,mujoco.mjtObj.mjOBJ_ACTUATOR,pre+x) for x in ('servo1_pos','servo2_pos')])
        def reset(i):
            q=qadr[i]; tilt=rng.uniform(.7,1.55); theta=rng.uniform(0,2*np.pi)
            data.qpos[q:q+7]=[0,0,.002,np.cos(tilt/2),np.sin(tilt/2)*np.cos(theta),np.sin(tilt/2)*np.sin(theta),0]
            data.qpos[q+7:q+9]=0
        for i in range(args.robots): reset(i)
        mujoco.mj_forward(model,data); obs=np.zeros((args.robots,8))
        print(f'{args.robots} robots in one viewer. Close the viewer to stop.')
        with mujoco.viewer.launch_passive(model,data) as viewer:
            while viewer.is_running():
                started=time.monotonic()
                for _ in range(20): mujoco.mj_step(model,data)
                for i in range(args.robots):
                    obs[i,:3]=data.xmat[bodyids[i]].reshape(3,3)[2,:]
                    obs[i,3:6]=data.qvel[dofadr[i]+3:dofadr[i]+6]
                    obs[i,6:8]=data.ctrl[actids[i]]
                actions,_=policy.predict(norm.normalize_obs(obs),deterministic=True)
                for i in range(args.robots):
                    data.ctrl[actids[i]]=actions[i]
                    if data.qpos[qadr[i]+2]<-.08: reset(i)
                mujoco.mj_forward(model,data); viewer.sync()
                delay=.02-(time.monotonic()-started)
                if delay>0: time.sleep(delay)
    finally:
        norm.close()
        if temp and temp.exists(): temp.unlink()
if __name__=='__main__': main()







