# Why Portal?

## The economics of a used tablet

A development board with a 7″ touchscreen costs about **$37**. On Swappa, used 10″ Fire tablets have sold for about **$40**.

For the extra $3 you get a bigger screen, cameras, speakers, a battery and a computer that runs a web browser, all in a finished case.

Portal works on any screen that can display a browser window. You can use a compatible browser built into your TV or plug a laptop into it. At your desk, you can just drag a browser window onto a second monitor.

[Pair the browser](GUIDE.md#viewer-pairing) and give it a name. An AI agent you authorize can write an app, put it on that screen and [get a response](GUIDE.md#results-and-observations) when you interact with it.

| Hardware | Price (USD) |
| --- | ---: |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526), board only | $6 |
| Used Fire HD 8 Plus (2022, 32 GB) | $32 |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $36.99 |
| Used [Fire HD 10 (2023, 32 GB)](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023) | $40 |

Board prices are retail listings. Tablet prices are rounded averages from a small sample of [Swappa sales reported in October 2026](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/).

A battery that barely lasts through a movie makes a tablet a lot less appealing to a secondhand buyer. It matters much less on a kitchen wall next to an outlet.

The $6 microcontroller still has its place. If you’re measuring soil moisture in six pots, you want six low-power sensors. You probably only want one screen telling you which plant needs water.

## The screen you already have

> Keep the failing tests on my other monitor. As you fix them, cross them off.

You can keep working in your editor and glance over when you want to see how it’s going. If the whole team is waiting for the build, put the same view on the TV across the room.

For many people, the marginal hardware cost is **$0**. Sometimes the screen is already in the right place. Sometimes it’s in a drawer.

The phone in your pocket probably has a better screen, a faster processor and a better camera than your old one. It also has a habit of leaving the kitchen whenever you do.

**Your old phone is valuable precisely because you’re willing to leave it somewhere.**

Leave it on the counter and anyone can check the timers, even if the person who set them has taken the dog out. Every time someone upgrades a phone, another room could get a screen. Portal can reach all of these places without shipping any hardware.

## What runs in the browser?

A tablet manufactured five years ago can benefit from an AI model released this morning. The model can run on a server. The browser only has to run the page it writes.

Browser updates can give the page access to hardware that’s been there for years. The tablet can lose resale value every year and keep getting more useful on your wall.

An agent can also [check what each browser supports](GUIDE.md#discover-capabilities). For example, it could use a camera in one room to show a notification in another.

## A washing machine with no API

Your fifteen-year-old washing machine has no Wi-Fi. It does have a little red light that goes out when the cycle finishes.

Prop an old phone on a shelf facing the machine and ask your agent to let you know when the laundry’s done.

The [camera example in the guide](GUIDE.md#process-camera-frames-locally) gets you most of the way there. With [Trusted mode](GUIDE.md#trusted-mode) and camera permission, the browser samples a frame every two seconds, shrinks it to a single pixel and checks how bright it is.

The example measures the whole room. For the washing machine, the agent could change a few lines to sample just the red light. Keep the tab visible and the phone could take 1,800 readings over an hour, then [wake the agent](GUIDE.md#wake-an-agent-on-state-changes) once, when the light goes out. The video never needs to leave the phone.

The agent can write the program that decides what’s worth its attention. It could then [flash “Laundry’s done”](GUIDE.md#overlays) over the test results on your second monitor.

## What does it cost to change your mind?

Say you mount a screen by the front door to show [train departures](examples/transit-board/). A week later you realize you always check the trains on your phone before you get downstairs.

Meanwhile, you’ve walked past the same overdue library book three mornings in a row.

So you ask your agent to put a [family calendar](examples/family-dashboard/) on the same screen and show anything you need to take with you in big letters. You’ve scrapped the departure board and kept every part you bought, right down to the screws in the wall.

You can decide where a screen belongs long before you know what it’s for.

## Software for an audience of one

> Thanksgiving dinner is at six. Work backward from these five recipes and put a timer for each dish on Kitchen. We only have one oven.

The most useful button on that screen might be **I just put the turkey in**.

Tap it twenty minutes late and the app works out when the oven will be free for the rolls. The timer for the potatoes on the stove keeps running.

“The two baking dishes don’t fit side by side” would be an odd checkbox in a cooking app. It’s a perfectly ordinary sentence to add to your request. The agent can hardcode that constraint along with the five recipes.

After dinner you clear the timers off the kitchen screen. You may never run that code again.

## Can’t the agent just serve a webpage?

Yes. If you’re sitting in front of one screen and happy to open a link, that’s probably all you need.

Now imagine you’re elbow-deep in bread dough. You ask your voice assistant to put the next step on the kitchen screen. Who’s going to open the link?

You already opened Portal and named that browser `Kitchen`. Your [agent](README.md#connect-your-agent) can put the recipe there while you keep kneading.

A coding agent could build that machinery too. Suppose it did, just for Thanksgiving. On Friday morning, which parts would you delete?

The timers and the oven schedule can go. You’d probably keep the part that remembers which screen is in the kitchen, [restores the screen](GUIDE.md#saved-screens) when it reconnects and lets you [choose which agents can use it](GUIDE.md#api-keys).

That’s the part Portal provides. You can give a new agent access to screens you’ve already paired. You could replace every app and every agent over the next few years and still call the same screen `Kitchen`.

The cheaper it gets to generate software, the more valuable it becomes to have somewhere to deploy it.

## One app, six screens

> Turn the living room TV into a scoreboard and everyone’s phones into buzzers.

Ten apps can take turns on the same TV. A single game of trivia might use six screens for an hour. Five of them arrived in people’s pockets.

Each paired phone displays one big button. When someone taps it, the phone [reports the buzz](GUIDE.md#results-and-observations). The agent can write a program that [listens for those events](GUIDE.md#wake-an-agent-on-state-changes), locks out the other buzzers and puts the first player’s name on the TV. Once the game starts, it can run without another model call.

The phones and the TV happen to be in the same room. As long as they can [reach the same Portal server](GUIDE.md#https-on-another-device), they don’t even have to be in the same country.

Your kids could draw a house on a tablet while their grandmother watches it take shape on her computer a few thousand miles away. She clicks a heart. It appears beside their drawing while they’re still coloring in the roof.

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
