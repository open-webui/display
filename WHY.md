# Why Portal?

## The economics of a used tablet

A development board with a 7″ touchscreen costs about **$37**. On Swappa, used 10″ Fire tablets have sold for about **$40**.

For the extra $3 you get a larger screen, cameras, a microphone, speakers, a battery and a computer that runs a web browser. Someone’s even put it all in a case for you.

Open Portal in that [browser](GUIDE.md#discover-capabilities), [pair it](GUIDE.md#viewer-pairing) and call it `Kitchen`. An AI agent you authorize can now write a little web app, put it on `Kitchen` and [get a response](GUIDE.md#results-and-observations) when you tap a button.

| Hardware | Price (USD) |
| --- | ---: |
| [Raspberry Pi Pico W](https://www.adafruit.com/product/5526), board only | $6 |
| Used Fire HD 8 Plus (2022, 32 GB) | $32 |
| [Waveshare ESP32-S3 with 7″ touchscreen](https://www.waveshare.com/esp32-s3-touch-lcd-7.htm?sku=27078) | $36.99 |
| Used [Fire HD 10 (2023, 32 GB)](https://developer.amazon.com/docs/device-specs/ft-device-specifications-firehd-models?v=firehd10_2023) | $40 |

Board prices are retail listings. Tablet prices are rounded averages from a small sample of [Swappa sales reported in October 2026](https://swappa.com/blog/used-amazon-fire-tablet-buyers-guide/).

A $6 microcontroller still makes sense for low-power jobs. If you’re measuring soil moisture in six pots, you want six sensors. You probably only want one screen telling you which plant needs water.

For that screen, the 8″ tablet came in $5 below the touchscreen board. The first owner already paid for the parts and assembly. You get to buy the whole thing at the going rate for a four-year-old tablet.

## Your old phone just got a new job

The phone in your pocket probably has a better screen, a faster processor and a better camera than the one in your drawer. It also has a habit of leaving the kitchen whenever you do.

**Your old phone is valuable precisely because you’re willing to leave it somewhere.**

Leave it on the counter and anyone can check the timers, even if the person who set them has taken the dog out.

For many people, the marginal hardware cost is **$0**. The next time someone in the house upgrades their phone, the garage might get a screen too. Between the secondhand market and the devices people keep, Portal can reach a lot of rooms without shipping any hardware.

## How the tablet gets better with age

A tablet manufactured five years ago can benefit from an AI model released this morning. The model can run on a server. The tablet only has to run the page it writes.

As coding models improve, they can write more useful apps for the same screen. On devices that still get browser updates, new APIs can give those apps access to hardware that’s been there all along.

The tablet can lose resale value every year and keep getting more useful on your wall.

## How often does an agent need to look at a room?

Suppose you want to know when the lights go out. The [example in the guide](GUIDE.md#process-camera-frames-locally) does this in about twenty lines of JavaScript. With [Trusted mode](GUIDE.md#trusted-mode) and camera permission, the browser takes a frame every two seconds, shrinks it to one pixel and checks how bright it is.

That’s 1,800 samples an hour. If the room starts out bright and goes dark once, the tablet sends two reports. The frames stay on the tablet.

Now suppose the light you care about is a little red LED on the washing machine. Averaging the whole frame would miss it. With the phone propped in place, the agent could adapt the same code to watch just the pixels around the LED.

While the tab is visible, the phone can do that work locally. A [webhook](GUIDE.md#outgoing-webhooks) can wake the agent when the light goes out.

The agent can write the program that decides what’s worth its attention.

## What does it cost to change your mind?

Say you spend $40 on a tablet for a [train departure board](examples/transit-board/). A week later you realize you always check the trains on your phone before you reach the front door.

Move the tablet to the kitchen and try a [family calendar](examples/family-dashboard/). You’ve scrapped the project and kept every part you bought.

You can decide where a screen belongs long before you know what it’s for.

## Software for an audience of one

> Thanksgiving dinner is at six. Work backward from these five recipes and put a timer for each dish on Kitchen. We only have one oven.

The most useful button on that screen might be **I just put the turkey in**.

Tap it twenty minutes late and the app works out when the oven will be free for the rolls. The timer for the potatoes on the stove keeps running.

“The two baking dishes don’t fit side by side” would be an odd checkbox in a cooking app. It’s a perfectly ordinary sentence to add to your request. The agent can hardcode that constraint along with the five recipes.

On Friday morning you [bring back the calendar](GUIDE.md#saved-screens). You may never run that code again.

## Can’t the agent just serve a webpage?

Yes. If you’re sitting in front of one screen and happy to open a link, that’s probably all you need.

Now imagine you’re elbow-deep in bread dough. You ask your voice assistant to put the next step on the kitchen tablet. Who’s going to open the link?

With Portal, the agent can send the next step to `Kitchen` over [HTTP or MCP](README.md#connect-your-agent). If the tablet is offline, Portal [saves the screen](GUIDE.md#saved-screens) and shows it when the browser reconnects.

A coding agent could build that machinery too. Suppose it did, just for Thanksgiving. On Friday morning, which parts would you delete?

The timers and the oven schedule can go. You’d probably keep the part that knows which tablet is in the kitchen, reconnects when it wakes up and lets you [choose which agents can use it](GUIDE.md#api-keys).

That’s the part Portal provides. You can give a new agent access to screens you’ve already paired. You could replace every app and every agent over the next few years and still call the same screen `Kitchen`.

The cheaper it gets to generate software, the more valuable it becomes to have somewhere to deploy it.

## One app, six screens

> Turn the living room TV into a scoreboard and everyone’s phones into buzzers.

Ten apps can share one kitchen tablet. A single game of trivia might use six screens for an hour. Five of them arrived in people’s pockets.

Each paired phone displays one big button. When someone taps it, the phone [reports the buzz](GUIDE.md#results-and-observations). The agent can write a program that [listens for those events](GUIDE.md#wake-an-agent-on-state-changes), locks out the other buzzers and puts the first player’s name on the TV. Once the game starts, it can run without another model call.

The phones and the TV happen to be in the same room. As long as they can [reach the same Portal server](GUIDE.md#https-on-another-device), they don’t even have to be in the same country.

## Long distance

Your kids are drawing a picture on a tablet. A few thousand miles away, their grandmother has an old tablet on a shelf in her living room.

As they draw, the picture takes shape on her screen. She taps the heart underneath it. The kids are still coloring in the roof when they see a little heart appear in the corner. Grandma’s seen it.

Over time, her screen might start to look like a refrigerator door covered in drawings and handwritten notes.

## Software as a gift

You and your partner live in different cities. A week before your anniversary, you find an old tablet in a drawer and ask your agent to make something for the two of you.

> Draw us a house with two rooms. Put my guitar in one and her plants in the other. Show the house on both our tablets. When either of us gets home, let us tap our window to turn on the light.

Over the next few evenings you add the view from your first apartment and the orange cat that used to climb in through the kitchen window. Tap the guitar and it plays a recording of the two of you trying to get through the same song without laughing.

For your anniversary, you wrap up the old tablet with the house already on it.

A few nights later, you glance up from your book and see that the light in her room has come on. You know she’s home. Neither of you has to start a conversation.

The Thanksgiving app lasted a day. A year later, you’re both still turning on the lights.

An app store could have recommended a hundred ways to keep in touch. It was never going to put that cat in that window.

The most valuable piece of software you own might have exactly two users.

One of them made it for the other.

---

[Try Portal](README.md#try-portal) · [Run an example](examples/README.md#run-an-example)
