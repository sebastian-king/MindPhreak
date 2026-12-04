<img src="MindPhreak.png" width="75"/>

# MindPhreak

*Our official HackUTA 2018 submission, write-up & media can be found on [DevPost](https://devpost.com/software/mindphreak).*

After seeing the hardware on offer to us, we decided to push the boundaries of what we could make.

## The device
MindPhreak quantifies output from the brain and uses it to control a moving robot. The potential benefit of our system huge, as it could provide communications and movement to people that suffer from debilitating diseases, such as quadraplegia, locked-in syndrome and ALS.

## How it works
MindPhreak works by using an EEG reader, a compact headband made by Muse. It is commercially made for helping people meditate and be calm, however we used its EEG feedback to read certain thoughts and nuances of the mind. This allows us to identify known thoughts, such as stroking a cat to mean "turn left" or eating an apple to mean "turn right".

Once the data from the headset has been read and the command identified, the instruction is sent to a microcontroller onboard the robot and it moves, responding directly to the thought that the wearer just thought.

## Challenges
Our biggest challenge did not actually involve the headset, but rather was in configuring the networking. The microcontrollers at our disposal had either faulty WiFi chips or were poorly compatible with the debian system we loaded, and therefore we spent many hours struggling trying to get connectivity. We did eventually remedied the problem by using nmcli to manually handle all of the WiFi configuration errors.

Our second biggest challenge was, of course, to interpret the headset data. The data is a two-way stream over a Bluetooth serial connection, as binary message of 150 characters long. We must manually send keep-alive responses and command the headset to send the different types of metrics it supports. For example, we must push fff to get readings from the forehead and ears, but ffff to read the gyro, accelerometer, etc.

We're proud of our adversity, diligence, and our ability to weave this project together.

## The Team
We're a team of four undergraduate students from the University of North Texas, studying computer science and engineering.

## The Future
The possibilities are endless for MindPhreak. Together we are always trying to automate and improve lives, every time we can automate a daily task we make it more accessible for people with disabilities. The Robot we created can be controlled by quadraplegics. Eventually, it can be used to drive a wheelchair just with thoughts.

## The headset link

The Muse talks over a Bluetooth serial connection, two ways, in binary
messages of 150 characters. It has to be told which metrics to send and it
has to be kept alive: `fff` asks for the forehead and ear electrodes, `ffff`
asks for the gyro and accelerometer. Miss the keep-alives and it goes quiet.

## Running the robot

```
pip install -r requirements.txt
python -m mindphreak --port /dev/ttyUSB0 --file filedrive.txt
```

The Windows-side interpreter sends the command over HTTP to
`webdrive.php` on the Pi, which writes it to a file, and this reads that
file. A command is two motor speeds, as the Arduino sketch expects:

```
120 120     both forward
-80 80      turning on the spot
0 0         stopped
STOP        shut the loop down
```

## Tests

```
pip install -r requirements-dev.txt
pytest
```

The command parsing and the watchdog are plain functions, so the suite runs
with no robot, no headset and no serial port.

There is a second suite that opens a real tty:

```
pytest tests_integration
```

It runs the drive loop through pyserial against a kernel pty pair, so the
bytes go over a real serial port rather than into a Python object, and the
final stop is checked on the wire. CI runs it on every push. It skips on
Windows.

## What changed since the hackathon

The original loop is in `legacy/drive.py`. It was Python 2, so it no longer
runs, and two things in it were worth more than a straight port.

The first is the watchdog. The old loop sent the last command it had read,
over and over, with no expiry. If the interpreter crashed, or the headset
dropped its Bluetooth link, or the file simply stopped being written, the
robot carried on at the last speed with nobody steering it. A command is now
good for one second, and after that the motors stop.

The part worth saying out loud is where that second is measured from. A
dead writer leaves the file on disk holding its last command, so the read
keeps succeeding and the text keeps parsing. A watchdog fed on reads alone
would be re-armed every pass and would never fire, which is exactly what
the first version of this did. Freshness comes from the file's modification
time instead, because that is the only thing in the chain that stops moving
when the other end dies.

The loop also stops the motors on the way out, including when it exits on
an error, and a failing final write is logged rather than replacing the
exception that caused it.

The second is checking the command. Whatever was in the file went straight
to the motor driver, so a half-written line or a stray byte was sent as-is.
Commands are parsed now, and a speed outside what the driver accepts is
refused rather than clamped. Clamping was the first thing I wrote and it is
the wrong call here: a value past the limit is evidence the frame is
corrupt, and clamping turns that evidence into a full-speed command. The
watchdog already holds the last good command through one dropped frame, so
refusing costs nothing.

Both matter more here than on a normal robot. This was pitched at driving a
wheelchair for people with quadriplegia, and a chair that keeps going when
the link drops is the one failure it cannot have.

## What this does not protect against

The watchdog is cooperative: only the drive loop advances it. A stall
inside the read, a blocked write, or the process being stopped outright
leaves the last command on the wire. For anything carrying a person the
deadman belongs in the Arduino sketch, which is not in this repository.
