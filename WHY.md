# Why Portal?

## The economics of a used tablet

A 7″ touchscreen development board costs about **$37**. A used 10″ tablet sold for about **$40**.

For the extra $3, you got a larger screen, cameras, a microphone, speakers, a battery, a finished enclosure and a computer that runs a web browser. An entire 8″ tablet came in $5 below the board.

| Hardware | Price (USD) |
| --- | ---: |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526), board only | $6 |
| Used Fire HD 8 Plus (2022, 32 GB) | $32 |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $36.99 |
| Used [Fire HD 10 (2023, 32 GB)](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023) | $40 |

Board prices are retail listings. Tablet prices are rounded averages from a small sample of [Swappa sales reported in October 2026](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/).

The secondhand market prices that tablet against newer tablets. If you’re building a kitchen display, you’re comparing it with the cost of buying the parts and putting them together. The first owner already paid for that work.

Power still matters. On an always-on display, a difference of just two watts costs about $3.50 a year at $0.20 per kWh.

Microcontrollers still shine at low-power sensing. If you’re measuring soil moisture in six pots, you want six sensors. You probably only want one screen telling you which plant needs water.

Open Portal on that screen in a [compatible browser](GUIDE.md#discover-capabilities). [Pair it](GUIDE.md#viewer-pairing) and call it `Kitchen`. Now any agent you authorize can put an app there and [hear back when you tap the screen](GUIDE.md#results-and-observations).

## Your old phone just got a new job

The phone in your pocket probably has a better screen, a faster processor and a better camera than the one in your drawer. It also has a habit of leaving the kitchen whenever you do.

**Your old phone is valuable precisely because you’re willing to leave it somewhere.**

By the front door, it can show the next train. In the garage, it can keep the repair instructions on the workbench while you go looking for a wrench. The agent can run elsewhere. The phone only has to run the page.

**For many people, the marginal hardware cost is $0.**

That may be Portal’s biggest distribution advantage. The secondhand electronics market already doubles as a hardware supply chain for AI agents. Every time someone upgrades a phone and keeps the old one, another device becomes available without even changing hands.

## Hardware depreciates, intelligence appreciates

A tablet can lose most of its resale value and still be just as good at showing you when the next train leaves. Short battery life matters less on a wall next to an outlet.

Meanwhile, a model upgrade on a server can improve the software an agent writes for every room. On devices that still receive browser updates, new APIs can put more of the existing hardware to work. Give the browser access to the GPU and an agent can draw a [live 3D transit map](examples/transit-board/) where yesterday you had a timetable.

Portal can benefit from all three trends without manufacturing a device, training a model or building a browser.

## What does it cost to change your mind?

Say you spend $40 on that departure board. A week later you realize you always check the trains on your phone before you reach the front door.

Move the tablet to the kitchen and try a [family calendar](examples/family-dashboard/). You’ve abandoned the idea and kept every part you bought.

You can decide where a screen belongs long before you know what it’s for.

## Software for an audience of one

> Thanksgiving dinner is at six. Work backward from these five recipes and put a timer for each dish on Kitchen. We only have one oven.

A recipe app has a large market. A cooking schedule built around these five dishes, this oven and the fact that the turkey just went in twenty minutes late has an audience of one household for one evening.

The calendar already justified the $40 tablet. Dinner only has to justify the cost of generating the app. Tomorrow morning, [the calendar comes back](GUIDE.md#saved-screens).

An application can be worth making even if nobody ever uses it twice.

## What comes back from the room?

> Turn the living room TV into a scoreboard and everyone’s phones into buzzers.

Ten apps can share one kitchen tablet. Here, one app might use six screens for an hour. Five of them arrived in people’s pockets.

Each paired phone needs one big button. When someone taps it, the phone can [report the buzz](GUIDE.md#results-and-observations). A program running the game can [listen for those events](GUIDE.md#wake-an-agent-on-state-changes) and send the winner’s name to the TV. No model needs to referee every tap.

The same principle applies to the camera. With [Trusted mode](GUIDE.md#trusted-mode) and camera permission, a browser can [sample the brightness of a room](GUIDE.md#process-camera-frames-locally) every two seconds. That’s 1,800 samples in an hour. If the lights go out once and stay out, the app sends two reports, one when it starts and one when the room goes dark. The frames stay on the tablet.

The agent can write the program that decides what’s worth its attention.

## Can’t the agent just serve a webpage?

Yes. If you’re sitting in front of one screen and happy to open a link, that’s probably all you need.

Now imagine you’re elbow-deep in bread dough. You ask your voice assistant to put the next step on the kitchen tablet. Who’s going to open the link?

With Portal, the browser already has a name. Your agent can send the next step to `Kitchen` over [HTTP or MCP](README.md#connect-your-agent). If the tablet is offline, Portal [saves the screen](GUIDE.md#saved-screens) and shows it when the browser reconnects.

An agent could build that machinery too. The reason to keep it around is that the next agent can use it. Give your cooking agent [access to Kitchen](GUIDE.md#api-keys) and your game host access to the TV and the paired phones. When game night ends, revoke the host’s key. The devices stay paired.

That’s the opportunity for Portal in ambient computing. The agents come and go, the devices stay put, and both sides benefit from a shared interface. Each new agent that supports Portal gives people another way to use the screens they’ve paired. Each household that pairs its screens gives developers another reason to support it.

You could replace every app and every agent over the next few years and still call the same screen `Kitchen`.

**The cheaper it gets to generate software, the more valuable it becomes to have somewhere to deploy it.**

[Try Portal](README.md#try-portal) · [Run an example](examples/README.md#run-an-example)
