# Why Portal?

> Turn the living room TV into a scoreboard and everyone’s phones into buzzers.

You might only want that app for an hour. Tomorrow you’ll want the family calendar back on the TV. Next week a different agent might run game night.

**The app can be temporary. The screen keeps its name, even when you switch agents.**

## Can’t the agent just serve a webpage?

Yes. If you’re sitting in front of one screen and happy to open a link, that’s probably all you need.

Now imagine you’re elbow-deep in bread dough. You ask your voice assistant to put the next step on the kitchen tablet. Who’s going to open the link?

With Portal, you’ve already [paired the browser](GUIDE.md#viewer-pairing) and named it `Kitchen`. An authorized agent can send the next step there over [HTTP or MCP](README.md#connect-your-agent). If the tablet is offline, Portal [saves the screen](GUIDE.md#saved-screens) and shows it when the browser reconnects.

An agent could build that machinery too. The reason to keep it around is that the next agent can use it. Give your cooking agent [access to Kitchen](GUIDE.md#api-keys) and your game host access to the TV and the paired phones. When game night ends, revoke the host’s key. The devices stay paired.

## What comes back from the room?

The agent can write a little HTML and JavaScript for each device. For game night, each phone needs one big button. When someone taps it, the phone can [report the buzz](GUIDE.md#results-and-observations). A program running the game can [listen for those events](GUIDE.md#wake-an-agent-on-state-changes) and send the winner’s name to the TV. No model needs to referee every tap.

The browser can also do work locally. With [Trusted mode](GUIDE.md#trusted-mode) and camera permission, the guide’s [brightness example](GUIDE.md#process-camera-frames-locally) samples camera frames on the device. It reports whether the room is bright, then sends another update only when that changes. The frames stay on the tablet.

## Why an old tablet?

A tablet can lose most of its resale value and still be just as good at showing you when the next train leaves. The model can run on a server while the tablet runs the page. When you upgrade the model, every room can benefit without anyone replacing a screen.

The price comparison gets interesting as soon as you add a touchscreen.

| Hardware | Example price (USD) | What you get |
| --- | ---: | --- |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526) | $6 | A Wi-Fi microcontroller board. Bring your own display. |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $36.99 | A board and touch display ready for your firmware. |
| Used Fire HD 8 Plus (2022) | $32 / $44 | An 8″ tablet with 32 GB / 64 GB of storage. |
| Used Fire HD 10 (2023) | $40 | A 10.1″ tablet with 32 GB of storage. |

Board prices are retail listings. Tablet prices are rounded averages from [Swappa’s October 2026 snapshot](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/), based on a small number of sales.

In this example, **the entire 10″ tablet costs about $3 more than the 7″ touchscreen board**. That includes a [battery, cameras, speakers and microphone](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023), all assembled in a finished enclosure. The original buyer already paid for that work. Before buying used, check that the browser [supports the features you need](GUIDE.md#discover-capabilities).

For an always-on display, measure power too. At $0.20 per kWh, even a 2-watt difference costs about $3.50 a year.

Microcontrollers still shine at low-power sensing. If you’re measuring soil moisture in six pots, you want six sensors. You probably only want one screen telling you which plant needs water.

### What does it cost to change your mind?

Say you spend $40 on a tablet for a [train departure board](examples/transit-board/). A week later you realize you always check the trains on your phone. You can abandon the idea and keep using every part you bought.

Move it to the kitchen and try a [family calendar](examples/family-dashboard/). On Thanksgiving, ask your agent to work backward from a 6 p.m. dinner and put a timer on screen for each dish. The next morning, [bring the calendar back](GUIDE.md#saved-screens).

That Thanksgiving app might be worth using exactly once. It would be hard to justify buying hardware for it. With a screen already there, it costs **$0 in additional hardware**.

**Count the places you need a screen at the same time.** Ten ideas for the kitchen can share one tablet. A single game of trivia might need six screens, five of which are already in people’s pockets.

[Try Portal](README.md#try-portal) · [Run an example](examples/README.md#run-an-example)
