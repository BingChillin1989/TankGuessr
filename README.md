# TankGuessr

This is a discord bot made for guessing tanks based on a blurred image down to their precise versions (if they are relatively easy to recognize).

This bot was made because I've noticed that there are no tank/military vehicle guessing bots in discord fitting my criteria on a multitude of things, mainly in how images and accepted aliases of a vehicle are handled.

---

## How to play

1. Type `/tank` in a channel.
2. The bot posts a heavily pixelated image of a vehicle.
3. Type your guess in chat. Names and common aliases are accepted, and accents
   and punctuation are ignored.

-  During a round, buttons let you make the image **Clearer**, **Reveal** the
   answer, or turn on **Autoplay**.
-  The clearer the image when you guess, the more points you earn. A speed
   bonus rewards fast answers.

An example round that just started:

<img width="815" height="532" alt="image" src="https://github.com/user-attachments/assets/1f1d2f65-700b-4b2f-a576-558e9419ce5c" />

An example round that was ended with a **Reveal**:
   
<img width="827" height="731" alt="image" src="https://github.com/user-attachments/assets/35846d15-412e-4a8c-9d65-76a1e78282d7" />

## Commands

- `/tank [nation] [era] [type]` = Start a round. The optional filters can be combined, e.g. German WW2 heavy tanks.
- `/inspect <tank>` = Show a tank's info, aliases, guess rate and photos.
- `/tanklist [show]` = List all tanks by guess rate or by number of images.
- `/leaderboard` = Top players in the server.
- `/profile [user]` = A player's stats
- `/ping` = Check that the bot is online.


## Features

- profiles of each vehicle showing info about them
- Filter rounds by nation, era and vehicle type
- Per-server leaderboards and player profiles
- Autoplay, so you don't have to type `/tank` each time

### Setup

```bash
git clone [(https://github.com/BingChillin1989/TankGuessr)]
cd TankGuessr
python -m venv venv
source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file:

```
DISCORD_TOKEN=your-token-here
```

Run the bot:

```bash
python tankbot.py
```

On first run, invite the bot to a server and ping it by sending `@YourBot sync` (as the bot owner) to register the slash commands.

## Adding tanks

Tanks are defined in `tanklist.json`:

```json
{
  "name": "Tiger I",
  "prefix": "tiger1",
  "aliases": ["Tiger 1", "Tiger E"],
  "nation": ["Germany"],
  "type": ["Heavy Tank"],
  "era": "WW2"
}
```

`name` = The name shown to players <br/>
`prefix` = Image file prefix (see below) <br/>
`aliases` = Other accepted answers <br/>
`nation` = One or more nations <br/>
`type` = One or more vehicle types <br/>
`era` = e.g. WW1, Interwar, WW2, Cold War, Modern

### Images

Put images in the `images/` folder. <br/>
A tank with `"prefix": "tiger1"` uses every file named `tiger1.jpg`, `tiger1 (1).png`, `tiger1 (2).jpg`, and so on. <br/>
Run `python check_images.py` to find images no tank uses.

## Credits

Huge thanks to the tank community for posting many high quality pictures of tanks to the internet.

## Contributing

Anyone who knows what they are doing is free to add tanks, or optimize the code, and so on. <br/>
Just be careful in finding readable pictures for the specific tank's version that is distinguishable from an another version's picture.
