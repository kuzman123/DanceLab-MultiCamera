"""Camera-only calibration. No external lighting or serial connections."""
import io
import json
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageOps
from dancelab import profiles
from dancelab.config import load_toml
from dancelab.dcc import DCC
from dancelab.util import now, parse_shutter

ROOT = profiles.ROOT
NORMAL, LIVE = profiles.NORMAL, profiles.LIVE
# The marker crosses the central 80% of the screen in 2.5 seconds.
SPAN = 2500
LEAD = 300

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def pattern(draw, width, height, elapsed):
    """Two stationary yellow rails and one moving cyan stripe."""
    for fraction, color in ((.1,'#ffff30'),(.9,'#ffff30'),(.1+.8*elapsed/SPAN,'#20ffff')):
        x=width*fraction
        draw(x-width*.008,height*.2,x+width*.008,height*.8,color)

def decode(image):
    im=ImageOps.exif_transpose(image).convert("RGB")
    im.thumbnail((1200,900))
    r,g,b=np.asarray(im,dtype=float).transpose(2,0,1)
    def centers(mask):
        cols=np.flatnonzero(mask.mean(axis=0)>.14)
        return [float(np.mean(group)) for group in np.split(cols,np.where(np.diff(cols)>3)[0]+1) if len(group)>=3]
    rails=centers((r>b+35)&(g>b+35)&(g>65))
    bar=centers((b>r+35)&(g>r+35)&(g>65))
    check(len(rails)==2 and len(bar)==1 and rails[1]-rails[0]>.32*im.width,
          "Cannot read target. Frame both yellow rails and the cyan stripe, focus and check exposure.")
    fraction=(bar[0]-rails[0])/(rails[1]-rails[0])
    check(.035<fraction<.965,"Outside screen timing range. Check camera delay and disable self timer.")
    return fraction*SPAN

def summarize(rows):
    check(len(rows)>=6,"Too few samples.")
    delays=np.array([r["latency_ms"] for r in rows])
    center=float(np.median(delays))
    spread=float(np.percentile(abs(delays-center),95))
    check(0<center<2100 and spread<max(100,center*.65),"Inconsistent readings. Check framing and repeat.")
    return dict(latency_ms=round(center),jitter_ms=max(1,round(spread)),
                cycle_s=round(float(np.percentile([r["cycle_s"] for r in rows],90)),3),
                measured=datetime.now().isoformat(timespec="seconds"),samples=len(rows))

def validate(rows):
    """Fit on ten images, then evaluate a disjoint five-image holdout."""
    check(len(rows)==15,"Incomplete calibration. Need 10 training and 5 validation images.")
    check(len({r["file"].lower() for r in rows})==15,"Duplicate JPEG names. Use a counter in the filename template.")
    for row in rows:
        check(0 < row["latency_ms"] < 2100 and row["cycle_s"]*1000 >= row["latency_ms"]-20,
              "Impossible command-to-file or shutter timing.")
    fit=summarize(rows[:10])
    errors=[round(r["latency_ms"]-fit["latency_ms"],1) for r in rows[10:]]
    tolerance=min(150,max(35,fit["jitter_ms"]*1.5))
    passed=sum(abs(v)<=tolerance for v in errors)
    drift=abs(float(np.median(errors)))
    ok=(passed>=4 and drift<=max(25,tolerance*.65) and
        max(map(abs,errors))<=2*tolerance and fit["jitter_ms"]<=150 and
        max(abs(r["latency_ms"]-fit["latency_ms"]) for r in rows[:10])<=250)
    fit.update(validation=dict(status="PASS" if ok else "FAIL",errors_ms=errors,
               tolerance_ms=tolerance,within=passed,median_bias_ms=round(drift,1)))
    fit["cycle_s"]=round(float(np.percentile([r["cycle_s"] for r in rows],90)),3)
    return fit

def screen_shot(dcc,command,folder,exp,timeout,root,canvas,number,count):
    prev=dcc.get("lastcaptured")
    result={}
    start=now()
    def capture():
        try:
            result["sent"]=now()
            reply=dcc.capture(command)
            check(not reply or reply.strip().upper()=="OK",f"Capture rejected: {reply}")
            name=dcc.wait_for_file(prev,exp+timeout)
            result["cycle"]=now()-result["sent"]
            check(name,"No new JPEG. Check Save to PC.")
            result["name"]=name
        except Exception as exc:
            result["error"]=exc
    thread=None
    try:
        while True:
            elapsed=(now()-start)*1000
            canvas.delete("all")
            w,h=canvas.winfo_width(),canvas.winfo_height()
            pattern(lambda x,y,X,Y,c:canvas.create_rectangle(x,y,X,Y,fill=c,outline=""),w,h,min(SPAN,elapsed))
            canvas.create_text(w/2,h*.1,text=f"{'Measure' if number<=10 else 'Validate'}   {number} / {count}     Esc to stop",fill="white",font=("Segoe UI",22))
            root.update()
            if root.cancelled:
                raise KeyboardInterrupt
            if thread is None and elapsed>=LEAD:
                thread=threading.Thread(target=capture)
                thread.start()
            if thread and not thread.is_alive():
                break
            time.sleep(.005)
    finally:
        if thread:
            thread.join()
    if "error" in result:
        raise result["error"]
    name=result["name"]
    file=folder/name
    check(file.suffix.lower() in (".jpg",".jpeg"),"Select JPEG only.")
    source=file if file.is_file() else io.BytesIO(dcc.thumbnail(name))
    with Image.open(source) as im:
        visible=decode(im)
    return visible-(result["sent"]-start)*1000,result["cycle"],name

def measure(command,studio,mock,rows,display_ms=0):
    fake=root=dcc=None
    opened=False
    with tempfile.TemporaryDirectory() as temp:
        try:
            if mock:
                from dancelab.mock import MockDCC
                fake=MockDCC(temp,latency_s=.15 if command==NORMAL else .52,jitter_s=.012,transfer_s=.03).start()
            dcc=DCC(fake.url if mock else studio["dcc"]["url"],studio["dcc"]["timeout_s"])
            dcc.ping()
            path=dcc.session_folder()
            folder=Path(path)
            check(path and folder.is_dir() and not any(folder.iterdir()),"Select a new empty local session folder in DigiCamControl.")
            if command==LIVE:
                opened=True
                dcc.liveview_start()
                time.sleep(2.5)
                with Image.open(io.BytesIO(dcc.liveview_frame())) as frame:
                    frame.verify()
            exp=dcc.get_exposure_seconds()
            check(exp and 0<exp<=.021,"Use M mode and 1/50 s or faster. Verify the camera is connected.")
            count=15
            if not mock:
                import tkinter as tk
                root=tk.Tk()
                root.attributes("-fullscreen",True)
                root.cancelled=False
                root.bind("<Escape>",lambda e:setattr(root,"cancelled",True))
                root.protocol("WM_DELETE_WINDOW",lambda:setattr(root,"cancelled",True))
                canvas=tk.Canvas(root,bg="#202020",highlightthickness=0)
                canvas.pack(fill="both",expand=True)
                root.update()
                w,h=canvas.winfo_width(),canvas.winfo_height()
                pattern(lambda x,y,X,Y,c:canvas.create_rectangle(x,y,X,Y,fill=c,outline=""),w,h,SPAN/2)
                canvas.create_text(w/2,h*.1,text="Frame both rails. Press Space for 15 photographs. Esc cancels.",fill="white",font=("Segoe UI",20))
                root.ready=False
                root.bind("<space>",lambda e:setattr(root,"ready",True))
                while not root.ready:
                    root.update()
                    if root.cancelled:
                        raise KeyboardInterrupt
                    time.sleep(.02)
            for i in range(count):
                if i==10:
                    summarize(rows)
                    print("Validation: 5 fresh shots. Predictions use only the first 10.")
                if mock:
                    prev=dcc.get("lastcaptured")
                    before=now()
                    check(dcc.capture(command)=="OK","Mock camera rejected shot")
                    name=dcc.wait_for_file(prev,3)
                    cycle=now()-before
                    check(name and fake.captures,"Mock capture timed out")
                    actual=(fake.captures[-1][0]+fake.t0-before)*1000
                    image=Image.new("RGB",(1000,600),"#202020")
                    draw=ImageDraw.Draw(image)
                    pattern(lambda x,y,X,Y,c:draw.rectangle((x,y,X,Y),fill=c),1000,600,LEAD+actual+exp*500)
                    midpoint=decode(image)-LEAD
                else:
                    midpoint,cycle,name=screen_shot(dcc,command,folder,exp,studio["dcc"]["transfer_timeout_s"],root,canvas,i+1,count)
                latency=midpoint-exp*500+display_ms
                check(latency>0,"Nonpositive estimate. Check monitor delay and exposure.")
                rows.append(dict(file=name,latency_ms=round(latency,2),cycle_s=round(cycle,3),exposure_s=exp))
                print(f"{i+1}/{count}   estimated shutter {latency:.0f} ms   JPEG {cycle:.2f} s",flush=True)
            return validate(rows)
        finally:
            if root:
                root.destroy()
            if opened:
                dcc.liveview_stop()
            if fake:
                fake.stop()

def main():
    db=profiles.database()
    print("DanceLab Camera | Active profile:",db["active"] or "None")
    print("1  Practice (simulated)    2  Measure camera    3  Switch profile    Enter  Exit")
    action=input("> ").strip()
    if action not in ("1","2","3"):
        return
    mock=action=="1"
    name="Simulation"
    if not mock:
        print("Saved profiles:",", ".join(db["profiles"]) or "none")
        name=input("Camera + USB setup name: ").strip()
        check(0<len(name)<=70,"Enter a profile name of 1–70 characters.")
        if action=="3":
            check(name in db["profiles"],"Unknown profile.")
            db["active"]=name
            profiles.save(db)
            print("Active:",name,"Restart DanceLab.")
            return
    mode=input("1  Normal capture    2  Live view capture: ").strip()
    check(mode in ("1","2"),"Select 1 or 2.")
    command=NORMAL if mode=="1" else LIVE
    studio=load_toml(ROOT/"studio.toml")
    correction=0
    if not mock:
        print("Close other capture apps except DigiCamControl. Use M, 1/125 s, manual focus, fixed ISO, JPG.")
        print("Disable camera flash, self timer and bracketing. Set Save to PC to an empty local folder.")
        print("Close live view. Aim at the screen squarely in landscape. Space starts 15 shots (10 fit + 5 validation). Esc stops after current shot.")
        correction=float(input("Known monitor delay in ms [Enter = 0, uncorrected estimate]: ") or 0)
        check(0<=correction<=250,"Invalid display correction.")
        if input("Type READY to connect and show the target: ").strip()!="READY":
            return
    report=dict(camera=name,command=command,mock=mock,display_ms=correction,samples=[])
    path=ROOT/"logs"/("calibration_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".json")
    path.parent.mkdir(exist_ok=True)
    try:
        result=measure(command,studio,mock,report["samples"],correction)
        result["display_ms"]=correction
        report["result"]=result
    except (Exception, KeyboardInterrupt) as error:
        report["failure"]=str(error) or "Cancelled"
        raise
    finally:
        path.write_text(json.dumps(report,indent=2),encoding="utf8")
        print("Report:",path)
    print(f"Estimated latency {result['latency_ms']} ms   spread {result['jitter_ms']} ms   JPEG cycle p90 {result['cycle_s']} s")
    verdict=result["validation"]
    print(f"Validation {verdict['status']} | {verdict['within']}/5 within {verdict['tolerance_ms']} ms")
    print("Signed errors (ms):", verdict["errors_ms"])
    check(verdict["status"]=="PASS","Unreliable timing. Check camera, USB and display. No profile saved.")
    if mock:
        print("Simulation only. No profile changes.")
    elif input(f"Type SAVE to replace only {name} / {command} and activate it: ").strip()=="SAVE":
        db["profiles"].setdefault(name,{})[command]=result
        db["active"]=name
        profiles.save(db)
        print("Saved. Restart the multi-camera console.")

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Cancelled. No calibration saved.")
    except Exception as exc:
        print("Calibration failed:",exc)
        raise SystemExit(1)
