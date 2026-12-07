# DanceLab Multi-Camera

> **digiCamControl is required for real camera operation.** Keep it running for real captures, camera preview, motion detection and camera calibration. Rehearsal and simulated calibration work without it. [Download digiCamControl](https://www.digicamcontrol.com/download) · [Installation instructions](#install-and-configure-digicamcontrol)

DanceLab helps you photograph a dancer without pressing the shutter for every shot. You can ask it to take a picture every few seconds, follow the beat of a song, or wait until the dancer finishes a movement and holds a pose.

For example, if you’re photographing a turn, choose **Freeze Pose** and ask the dancer to turn and hold the finish. DanceLab watches the camera’s live view for movement followed by stillness, then tells the camera to take a picture. You can adjust how still the dancer needs to be and how long to wait.

**Multi-Camera** means you can save timing profiles for different cameras and switch between them. You use **one camera at a time**. A moving stripe on your monitor helps estimate shutter delay without a flash.

[Download the Windows release](https://github.com/kuzman123/DanceLab-MultiCamera/releases/latest) · [Complete operator guide](HOWTO.md) · [Camera setup](HOWTO.md#calibrate-a-camera) · [Validation](HOWTO.md#understand-validation) · [Troubleshooting](HOWTO.md#troubleshooting)

> **Testing status** — Automated tests use simulated cameras and synthetic images. The screen method still needs verification on physical cameras. A passing result measures consistency and can include a systematic display delay.

![Freeze Pose movement and hold thresholds](docs/screenshots/freeze-pose.png)

*Freeze Pose in rehearsal. The shaded interval shows how long the dancer must hold still before capture.*

## Get this edition

[Download the multi-camera ZIP](https://github.com/kuzman123/DanceLab-MultiCamera/archive/refs/heads/main.zip) and extract it to a writable folder. To use Git instead, run the following in PowerShell.

```powershell
git clone https://github.com/kuzman123/DanceLab-MultiCamera.git
cd DanceLab-MultiCamera
```

Only one application should control a camera at any time.

## First run on Windows

1. Install Python 3.11 or newer with the Windows launcher and Tcl/Tk. Open PowerShell in the folder containing `control_panel.py`.
2. Run `py -3 -m pip install -r requirements.txt`.
3. Double-click **Start DanceLab.bat**. The local console opens at [127.0.0.1:8766](http://127.0.0.1:8766/). Keep the terminal open.
4. Choose **Pixilation → Rehearsal**, set **Frame limit** to **3** and click **Start rehearsal**. Check the three gray test images in **Session review**.
5. Stop the run and press Ctrl+C in the server terminal. Double-click **Calibrate Camera.bat** and choose **1** to practice without hardware.

## Install and configure digiCamControl

1. Open the [official digiCamControl downloads page](https://www.digicamcontrol.com/download) and choose **digiCamControl Stable Version**. Virtual Webcam and LightBox are separate products.
2. Run the downloaded Windows setup executable, follow the installer prompts and install any required components it offers. DanceLab’s Python dependency installer does not install digiCamControl.
3. Connect one camera by USB, switch it on and launch digiCamControl. Select the camera and confirm it responds. Close other programs that might control it.
4. In digiCamControl, open **Settings → Webserver**. Enable the web server and **Allow interaction via web server**. Use port **5513** and keep digiCamControl open. See the [official settings guide](https://digicamcontrol.com/learn/userguide/settings).
5. Select **Save to PC**, choose a writable session folder and set the camera to JPEG. For calibration, use a fresh empty folder for each pass.
6. Start DanceLab and click **Check devices** while idle. Look for **DCC online** and **Camera responding**. If either check fails, verify USB and open [the local digiCamControl server](http://127.0.0.1:5513/) on the same PC. DanceLab’s own console uses port **8766**.

## From rehearsal to a real shoot

| Task | What to do |
|---|---|
| Measure a camera | Follow the [screen target instructions](HOWTO.md#calibrate-a-camera). Choose **2** in the wizard. Each pass takes 10 measurement shots and 5 validation shots. |
| Save timing | Review the errors. Type **SAVE** after a pass. Repeat with the same profile name and a fresh folder for live view if supported. |
| Switch cameras | Stop the server. Choose **3**, enter the saved profile name exactly and restart. Selection is manual. |
| Take a real picture | Verify the output folder, choose **Camera only**, set a one-frame limit and confirm. Check the JPG before starting a long run. |
| Add lighting later | Read [Optional DMX hardware](HOWTO.md#optional-dmx-hardware). Output is disabled by default. No personal fixture map is bundled. |

## Choose a capture mode

| Mode | With camera only | Optional lighting |
|---|---|---|
| 01 Pixilation | Fixed-interval frames | Pose cue and brightness cycle |
| 02 Beat Lock | WAV or manual count-in with beat-aligned captures | Beat accents |
| 03 Big Move | Trigger on a motion threshold | Synchronized light |
| 04 Freeze Pose | Trigger when movement settles | Pose lighting |
| 05 Motion Bend | Ambient long-exposure blur | Ramps, sweeps and bursts |
| 06 Strobe Echo | A single long exposure | Repeated light pulses create distinct copies |
| 07 Chrono Takes | Numbered sequences | Countdown cues and take lighting |

Big Move, Freeze Pose and motion-triggered long exposures require working live view. A camera that supports ordinary tethered capture may lack live-view capture. Read the [operator guide](HOWTO.md) for settings, calibration errors, data storage and recovery.

## Interface screenshots

These screenshots show the running console in Rehearsal with DMX off. The [operator guide](HOWTO.md) illustrates every mode. Select an image to see the controls at full size.

| Beat Lock | Chrono Takes |
| --- | --- |
| ![Beat Lock beat grid](docs/screenshots/beat-lock.png) | ![Chrono Takes numbered frames](docs/screenshots/chrono-takes.png) |
| **Strobe Echo** | **Simulated live preview** |
| ![Strobe Echo pulse timing](docs/screenshots/strobe-echo.png) | ![Big Move simulated dancer and motion meter](docs/screenshots/motion-preview.png) |
