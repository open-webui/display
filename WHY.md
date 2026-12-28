# Why Portal?

Your agent can work for an hour without you, but everything it has to tell you ends up in a chat window you have to go and check. It can write any interface you’d want, and it has nowhere to put one.

Portal gives it somewhere. Open Portal in a browser, name that screen once, and any agent you allow can use it.

> Keep the failing tests on my other monitor. As you fix them, cross them off.

You can get on with something else and glance over when you want to know how it’s going. If the agent needs a decision from you, it can [put the question on the screen](examples/approval-terminal/) and wait for your answer.

One chat window is easy enough to check. It gets harder with every agent you add, and with every hour they can work without you.

**As AI makes software nearly free to generate, the scarce and valuable thing becomes a place to put it.**

## Can’t the agent just serve a webpage?

Yes. If you’re sitting in front of one screen and happy to open a link, that’s probably all you need.

Now imagine it’s Thanksgiving and you’re elbow-deep in bread dough. You tell your voice assistant:

> Dinner is at six. Work backward from these five recipes and put a timer for each dish on Kitchen. We only have one oven, and the two baking dishes don’t fit side by side.

Who’s going to open the link?

With Portal, nobody has to. You [paired that browser](GUIDE.md#viewer-pairing) once and named it `Kitchen`, so your [agent](README.md#connect-your-agent) can put the app there while you keep kneading.

## Couldn’t the agent build Portal too?

It could build the part that reaches your kitchen screen. Suppose it did, just for Thanksgiving. On Friday morning, which parts would you delete?

The timers and the oven schedule can go. You’d probably keep the part that remembers which screen is in the kitchen, [restores the screen](GUIDE.md#saved-screens) when it reconnects and lets you [choose which agents can use it](GUIDE.md#api-keys).

Now suppose you start using a second agent, from a different company, and it needs the kitchen screen too. The first agent built all of that for itself. The second would have to build it again, and you’d have two places to decide who can use your kitchen.

It makes more sense to keep the screens, their names and their permissions in one place that doesn’t belong to either agent. That’s the part Portal provides. You could replace every app and every agent over the next few years and still call the same screen `Kitchen`.

## The screens you already have

Any screen with a compatible browser can be a Portal, including your TV, a second monitor or the old tablet in a drawer. They’ve already been built, shipped and paid for. For many people, the marginal hardware cost is **$0**.

If you do need another one, it doesn’t have to cost much.

| Hardware | Price (USD) |
| --- | ---: |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526), board only | $6 |
| Used Fire HD 8 Plus (2022, 32 GB) | $32 |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $37 |
| Used [Fire HD 10 (2023, 32 GB)](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023) | $40 |

Board prices are retail listings. Tablet prices are rounded averages from a small sample of [Swappa sales reported in October 2026](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/).

The Pico has 264 KB of memory and no screen. It’s great for reading a soil sensor, but it can’t open a webpage. The $37 board adds a touchscreen, and it still can’t run a modern browser. You’d be writing firmware for every new idea.

For $3 more, the larger tablet has a bigger screen, cameras and speakers, all in a finished case. Its battery is probably tired, which matters much less on a kitchen wall next to an outlet. And it can run whatever page your agent writes.

Your screens don’t all have to be in one place, either. Any screen that can [reach your Portal server](GUIDE.md#https-on-another-device) will do, including one in another city.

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
