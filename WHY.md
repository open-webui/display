# Why Portal?

Your agent can work for an hour without you, but everything it has to tell you ends up in a chat window you have to go and check. It can write any interface you’d want, and it has nowhere to put one.

**As AI makes software nearly free to generate, the scarce and valuable thing becomes a place to put it.**

Portal gives your agent that place. Open Portal in a browser, name that screen once, and any agent you allow can use it.

> Keep the failing tests on my other monitor. As you fix them, cross them off.

You can get on with something else and glance over when you want to know how it’s going. If the agent needs a decision from you, it can [put the question on the screen](examples/approval-terminal/) and wait for your answer.

## Isn’t chat good enough?

Chat is a good way to ask for something. It’s a bad place to keep it. Ask for a cooking schedule in the morning, and by dinner it’s forty messages up, along with every change you made since. A screen shows the schedule as it stands now.

You also have to remember to go back and read a chat, and there’s one more to check for every agent you run. A timer next to the oven is there when you turn around, and nobody has to explain what it’s for.

That matters to everyone else in the kitchen, too. They can’t glance at your conversation with an agent, but they can all see the screen, including the people who’ve never used AI.

## The hardware is already there

Getting an agent into your kitchen sounds like a hardware problem. Somebody would have to design a device, manufacture it, ship it and persuade you to find room for it on the counter.

Most of that has already happened. Any screen with a compatible browser can be a Portal, and so can [many without one](GUIDE.md#screens-without-a-browser). It doesn’t have to be a separate device. It can be a window next to your editor, on the laptop you’re already using.

When you want one somewhere else, the TV already faces the couch, and the old phone in your drawer has a camera, a microphone and a speaker. If you allow it, an agent can use those to notice things you’d never type into a chat. For many people, the marginal hardware cost would be **$0**.

For a room that doesn’t have a screen yet, a used tablet costs about as much as a bare board with a touchscreen.

| Hardware | Price (USD) |
| --- | ---: |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526), board only | $6 |
| Used Fire HD 8 Plus (2022, 32 GB) | $32 |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $37 |
| Used [Fire HD 10 (2023, 32 GB)](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023) | $40 |

Board prices are retail listings. Tablet prices are rounded averages from a small sample of [Swappa sales reported in October 2026](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/).

Neither board can run a modern browser. You can set up the ESP32 once to show pictures of a Portal screen, and your agent can change what’s on it without new firmware. The tablet opens the page itself, so it also gets sound, video and smooth animation.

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

It doesn’t even have to be your kitchen. Any screen that can [reach your Portal server](GUIDE.md#https-on-another-device) will do, including one in another city.

Say you and your partner live in different cities, and you each have a screen in the kitchen.

> Make a window for both our screens. Mine shows the sky where she is, and hers shows the sky where I am.

You’re doing the dishes one night when it starts snowing where she is.

She’s never talked to your agent, and she doesn’t have to. Nobody would start a company to make that window, either.

The most valuable piece of software you own might have exactly two users.

One of them made it for the other.

---

[Try Portal](README.md#try-portal) · [Run an example](examples/README.md#run-an-example)
