# Why Portal?

There’s probably an old phone or tablet in a drawer somewhere in your home. It has a touchscreen, a camera, a microphone, speakers and a web browser. It’s only in there because you bought a better one.

Open Portal on it and your AI agent can put it to work. Say what you want, and the agent writes an app and puts it on that screen. If you allow it, the app can see and hear the room too.

Tonight it’s a set of kitchen timers. Tomorrow you can ask for something nobody has ever made an app for. Most devices do what somebody decided years before you bought them, but this one does whatever you need that day.

## The phone in your drawer

Here’s what the phone in that drawer is up against.

| Hardware | Price (USD) |
| --- | ---: |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526), board only | $6 |
| Used Fire HD 8 Plus (2022, 32 GB) | $32 |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $37 |
| Used [Fire HD 10 (2023, 32 GB)](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023) | $40 |
| The phone in your drawer | $0 |

Board prices are retail listings. Tablet prices are rounded averages from a small sample of [Swappa sales reported in October 2026](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/).

The Pico has 264 KB of memory and no screen. It’s great for reading a soil sensor, but it can’t open a webpage. The $37 board adds a touchscreen, and it still can’t run a modern browser. You’d be writing firmware for every new idea.

For $3 more, the larger tablet runs whatever page your agent writes. It has a bigger screen, cameras and speakers, all in a finished case. You also get a tired battery. That puts off secondhand buyers, but it matters much less on a kitchen wall next to an outlet.

The drawer isn’t the only place to look. Portal works on any screen that can display a compatible browser, including your TV or the second monitor on your desk. That hardware has already been built, shipped and paid for. For many people, the marginal hardware cost is **$0**.

> Keep the failing tests on my other monitor. As you fix them, cross them off.

The phone in the drawer even has one advantage over the better one in your pocket, which leaves the kitchen whenever you do.

**Your old phone is valuable precisely because you’re willing to leave it somewhere.**

You could leave it on a shelf facing your washing machine. The machine is fifteen years old and has no Wi-Fi, but it does have a little red light that goes out when the cycle finishes. Ask your agent to let you know when the laundry’s done.

The agent doesn’t have to sit there watching video. It can write a small program that [checks the light every two seconds](GUIDE.md#process-camera-frames-locally) in the phone’s browser and [wakes it](GUIDE.md#wake-an-agent-on-state-changes) once, when the light goes out. You’ll need to turn on camera access and [Trusted mode](GUIDE.md#trusted-mode) and keep the page visible. The video never has to leave the phone.

A better model could write a better program tomorrow, and the same old phone could run it. A browser update can even give that phone [abilities](GUIDE.md#discover-capabilities) it didn’t have when you put it in the drawer.

## Can’t the agent just serve a webpage?

Yes. If you’re sitting in front of one screen and happy to open a link, that’s probably all you need.

Now imagine it’s Thanksgiving and you’re elbow-deep in bread dough. You tell your voice assistant:

> Dinner is at six. Work backward from these five recipes and put a timer for each dish on Kitchen. We only have one oven, and the two baking dishes don’t fit side by side.

Who’s going to open the link?

With Portal, nobody has to. You [paired that browser](GUIDE.md#viewer-pairing) once and named it `Kitchen`, so your [agent](README.md#connect-your-agent) can put the app there while you keep kneading.

The most useful button on it might be **I just put the turkey in**. [Tap it](GUIDE.md#results-and-observations) twenty minutes late and the app works out when the oven will be free for the rolls. The bit about the baking dishes would be an odd checkbox in a cooking app. Here, the agent can just hardcode it.

A coding agent could build the machinery for reaching the screen, too. Suppose it did, just for Thanksgiving. On Friday morning, which parts would you delete?

The timers and the oven schedule can go. You’d probably keep the part that remembers which screen is in the kitchen, [restores the screen](GUIDE.md#saved-screens) when it reconnects and lets you [choose which agents can use it](GUIDE.md#api-keys).

That’s the part Portal provides. By Saturday the same screen could be coaching your workout, and by Monday it could be the family calendar. You could replace every app and every agent over the next few years and still call the same screen `Kitchen`.

It doesn’t even have to be your kitchen. Any screen that can [reach your Portal server](GUIDE.md#https-on-another-device) will do, including one in another city.

## Software as a gift

You and your partner live in different cities. A week before your anniversary, you find an old tablet in a drawer and ask your agent to make something for the two of you.

> Draw us a house with two rooms. Put my guitar in one and her plants in the other. Show the house on both our tablets. When either of us gets home, let us tap our window to turn on the light.

Over the next few evenings you add the view from your first apartment and the orange cat that used to climb in through the kitchen window. Tap the guitar and it plays a recording of the two of you trying to get through the same song without laughing.

For your anniversary, you wrap up the old tablet with the house already on it.

A few nights later, you glance up from your book and see that the light in her room has come on. She’s home. You go back to reading.

If you were making software for a million people, you’d probably leave out the bit about the baking dishes. You’d certainly leave out the cat.

The most valuable piece of software you own might have exactly two users.

One of them made it for the other.

---

[Try Portal](README.md#try-portal) · [Run an example](examples/README.md#run-an-example)
