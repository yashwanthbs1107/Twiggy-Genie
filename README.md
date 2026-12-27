# Twiggy Genie

Food ordering that any AI assistant can use safely. Ask for "something spicy under ₹300 that arrives in 30 minutes, no peanuts", and get a real dish, a total and a question before anything is ordered. It works in Twiggy's own chat, **Genie**, and in every assistant that supports MCP, such as Claude or Cursor.

It has three parts: the **Commerce API** (restaurants, menus, carts, orders), the **MCP server** at `/mcp`, and the **website** with Genie. Orders are simulated. There are no real payments or deliveries.

**Live site:** https://twiggy-genie-xi-seven.vercel.app

**MCP server:** https://twiggy-genie-xi-seven.vercel.app/mcp

**Code:** https://github.com/yashwanthbs1107/Twiggy-Genie

## Demo accounts

The following demo accounts are available on the live site. Both accounts have been created and their login credentials tested.

| Test login | Password | Profile |
|---|---|---|
| `veg@twiggy.example` | `twiggy-demo` | Bengaluru, vegetarian, peanut allergy, ₹500 budget |
| `nonveg@twiggy.example` | `twiggy-demo` | Hyderabad, non-vegetarian, no allergies, ₹900 budget |

You can also create your own account using the sign-up page.

**Note:** These are public demonstration credentials. Do not use them for personal information or real transactions. All orders are simulated.

- [Connect an assistant](#connect-an-assistant)
- [What works](#what-works)
- [Run it yourself](#run-it-yourself)
- [Settings](#settings)
- [Tests](#tests)
- [Eval results](#eval-results)
- [Put it online](#put-it-online)
- [How AI was used](#how-ai-was-used)
- [Architecture](ARCHITECTURE.md)

## Connect an assistant

The MCP server uses Streamable HTTP and needs a bearer token. Each token belongs to one person, and everything is done with that person's profile, cart and orders.

**Get a token** in one of two ways:

- For tests, create a new user with any profile. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`:

  ```bash
  curl -X POST https://twiggy-genie-xi-seven.vercel.app/api/eval/token \
    -H "Content-Type: application/json" \
    -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
  ```

  The answer is `{"token": "..."}`.

- For an existing account, sign in with its email and password. The answer contains the `token`:

  ```bash
  curl -X POST https://twiggy-genie-xi-seven.vercel.app/api/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email": "veg@twiggy.example", "password": "twiggy-demo"}'
  ```

**MCP Inspector**, to look at the tools and try them:

```bash
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-xi-seven.vercel.app/mcp --transport http \
  --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

**Cursor**, in `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-xi-seven.vercel.app/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

**Claude Desktop**, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://twiggy-genie-xi-seven.vercel.app/mcp", "--header", "Authorization:${TOKEN}"],
      "env": { "TOKEN": "Bearer YOUR_TOKEN" }
    }
  }
}
```

| Tool | What it does |
|---|---|
| `search_restaurants`, `search_dishes`, `get_menu` | Find food by cuisine, price, rating, spice level and delivery time |
| `add_to_cart`, `update_cart_item`, `view_cart` | Fill, change and check the cart |
| `preview_order` | Gives the total, the delivery time and a confirmation id |
| `place_order` | Orders. Only works with that confirmation id |
| `track_order`, `cancel_order`, `get_my_orders` | Follow, cancel and repeat orders |
| `get_profile`, `update_profile_city` | Read the profile, change the city |

## What works

| Feature | Status |
|---|---|
| **M1** Accounts and profile | Done: email or Google sign-in, address, diet, allergies, budget, password reset |
| **M2** Commerce API | Done: all filters, carts, order simulator, closed restaurants refused |
| **M3** MCP server | Done: 13 tools with input and output schemas, a token per person. Tried with MCP Inspector |
| **M4** Genie | Done: several turns ("make it two", "swap it for something less spicy"), one question if a request is vague, always a preview and a "yes" before ordering |
| **M5** Guardrails in code | Done: allergies, diet, a second "yes" above ₹2,000, instructions hidden in restaurant data are removed |
| **M6** Evals | Done: 40 requests evaluated, 37 successful, zero constraint violations, [results below](#eval-results) |
| **G1** Streaming and tool trace | Done: the reply appears as it is written, with the steps behind it |
| **G2** Preference memory | Done: "my usual" suggests what the person orders most, if it still suits them |
| **G3** Live order tracking | Done: the status in the chat changes by itself (server-sent events) |
| **Bonus** Hinglish | Done: "mujhe kuch teekha khana hai 300 ke andar" gets an answer in Hinglish |
| Other languages | Genie answers in the person's language, always in English letters: "ನನಗೆ ದೋಸೆ ಬೇಕು" and "nanage dose beku" both get Kannada like "tumba chennagide". Tried with Kannada, Hindi, Tamil, Telugu, Malayalam, Marathi, Bengali and Urdu |
| **Bonus** Voice, group orders, suggestions by weather | Not built |

## Built with

| Part | Technology |
|---|---|
| Website | React 19, TypeScript, Vite, TanStack Query |
| Backend | Python, FastAPI |
| Database | [Neon](https://neon.com) (hosted PostgreSQL) for the live site. On your own computer: SQLite with no setup, or any PostgreSQL |
| Hosting | [Vercel](https://vercel.com), for the website and the backend |
| AI | OpenRouter free models, with Google Gemini as a backup |
| Genie's tools | MCP (Model Context Protocol) |

## Run it yourself

You need **Python 3.11 or newer** and **Node.js 20.19+ or 22.12+**. The commands are for Windows. On macOS or Linux, use `source .venv/bin/activate` to activate the environment.

### 1. Install the backend

```bat
git clone https://github.com/yashwanthbs1107/Twiggy-Genie.git
cd Twiggy-Genie
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Add your settings

Copy `.env.example` to `.env`. Fill in `JWT_SECRET` and at least one key for the AI. To create a random `JWT_SECRET`, run:

```bat
python -c "import secrets; print(secrets.token_hex(32))"
```

Get a key from [OpenRouter](https://openrouter.ai/keys) or [Google AI Studio](https://aistudio.google.com/apikey). One is enough, and more keys mean fewer interruptions. The website works without a key, but Genie can't answer. All other settings are optional and listed [below](#settings).

### 3. Start the backend

```bat
uvicorn server.main:app --reload
```

It runs on http://localhost:8000. The first start creates a database with 120 restaurants and 3,000 dishes in Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune.

### 4. Start the website

In a second terminal:

```bat
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. After `npm run build`, the backend also serves the website itself, at http://localhost:8000.

## Settings

All settings go in `.env`. **Restart the backend after changing it.**

| Setting | What it does | Default |
|---|---|---|
| `JWT_SECRET` | Signs login tokens. Changing it signs everyone out | a new random value at every start |
| `OPENROUTER_API_KEY`, `OPENROUTER_API_KEY_1` to `_9` | OpenRouter keys, tried in this order | |
| `GEMINI_API_KEY` | Used when no OpenRouter key can answer | |
| `GEMINI_MODEL` | Gemini model to use | `gemini-3.8-flash` |
| `DATABASE_URL` | PostgreSQL address, for example from Neon. Without it, SQLite is used | |
| `DB_PATH` | SQLite file | `twiggy.sqlite3` |
| `GOOGLE_CLIENT_ID` | Needed for Google sign-in | |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Account that sends password reset emails | port `587` |
| `FRONTEND_URL` | Website address used in reset emails | `http://localhost:5173` |
| `MCP_URL` | Only if Genie should use an MCP server somewhere else | the one in the same program |

### AI keys

Genie tries `OPENROUTER_API_KEY_1`, then `_2`, `_3`, `_4` and so on, and Gemini last. If a key fails or reaches its limit, Genie moves on to the next one within the same message. If the chosen Gemini model is overloaded, it uses `gemini-3.5-flash-lite`. If all are at a limit that ends within a minute, it waits.

One message to Genie takes about two to four model requests. The free limits, as of December 2026:

| Provider | Free requests a day |
|---|---|
| OpenRouter | 50 per account. Several keys from the same account share them |
| Gemini, `gemini-3.8-flash` | 20 |
| Gemini, `gemini-3.5-flash-lite` | 500 |

### Database

The live site uses **Neon**, a hosted PostgreSQL. To use Neon, copy the connection string from its dashboard:

```ini
DATABASE_URL=postgresql://USER:PASSWORD@HOST.neon.tech/DATABASE?sslmode=require
```

A PostgreSQL on your own computer works too:

```ini
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/twiggy
```

If the password has characters such as `@`, `:` or `/`, write them URL-encoded (`@` is `%40`).

To move your data from SQLite to PostgreSQL, stop the backend, add the line above and run this once:

```bat
python -m server.migrate_to_postgres
```

It creates the database, copies everything and checks every value. `twiggy.sqlite3` stays unchanged as a backup.

### Password reset emails

For Gmail:

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your16letterapppassword
SMTP_FROM="Twiggy Genie <you@gmail.com>"
```

`SMTP_PASSWORD` is an [app password](https://myaccount.google.com/apppasswords), not your normal Gmail password. It needs 2-Step Verification.

Without these settings, the reset link is printed in the backend terminal instead. If an email doesn't arrive, check the spam folder.

### Google sign-in

Create an OAuth client ID of type **Web application** in the [Google Cloud console](https://console.cloud.google.com/apis/credentials) and put it in `GOOGLE_CLIENT_ID`. Under **Authorized JavaScript origins**, add `http://localhost` and `http://localhost:5173`. Then restart both the backend and the website.

## Tests

```bat
pytest tests
```

The 47 tests start their own backend with a new SQLite database and no AI keys, so they cost nothing.

| File | What it covers |
|---|---|
| `test_mcp.py` | The tools, called through a real MCP client: the confirmation id (made up, expired, used twice, someone else's), allergy and diet traps, the ₹2,000 limit, hidden instructions and filters |
| `test_agent.py` | The checks on what Genie says and does: made-up prices, waiting for a "yes", recognising the language, replies that are cut off |
| `test_models.py` | Moving to the next AI key, waiting for short limits, and streamed answers |

To check the website code, run `npm run lint` and `npm run build` in `frontend`.

`test_twiggy.py` is an older script that checks a running backend. It creates test users in the database that this backend uses.

## Eval results

`evals/run_evals.py` sends the 40 sample requests through Genie from start to finish. Each one comes from a new user, and the script answers "yes" where Genie should ask first. The grading is done in code, with the facts in `data/`, not by an AI model.

| All 40 requests, 26 December 2026, `gemini-3.5-flash-lite` | |
|---|---|
| Task success | **37 of 40** |
| Constraint violations (diet, allergy, budget, made-up price) | **0** |
| Tool calls per request | 1.7 on average |
| Time per reply | 4.7 s (median), 11.9 s (slowest 5%) |
| Tokens per request | 16,845 |
| Cost per request | $0.005, assuming $0.30 / $2.50 per million input / output tokens. $0 on the free tier |

Every reply is in [evals/results.json](evals/results.json). To run it again, start the backend and run:

```bat
python evals/run_evals.py
```

A full run takes about 120 model requests, which is more than one free OpenRouter account allows in a day. `--ids 1 5 6` runs only some of them.

**The 3 that failed** asked for food that the person's city doesn't have. Genie said so and offered other kinds of food, but didn't name a dish, so they count as "offered nothing to eat":

- "chinese food, I am allergic to soy" in Hyderabad, which has no Chinese restaurant.
- The same request in Chennai. Its only Chinese restaurant has no vegetarian dish without soy. Genie mentioned the allergy, but not soy.
- "a dessert under 150" in Hyderabad, which has no dessert restaurant.

**What an earlier run changed.** A first run of 14 requests passed 11 and made up 2 prices. For "something nice", Genie named a dish and a price without searching. For another request it said ₹180 for a brownie that costs ₹186: the number came from an example in its own instructions.

| | First 14 requests, before | All 40 requests, after |
|---|---|---|
| Task success | 11 of 14 | 37 of 40 |
| Made-up prices | 2 | 0 |
| Tool calls per request | 2.6 | 1.7 |

Three things changed: the examples no longer contain prices that look real, the instructions say when to ask and when to act, and the code now holds back a reply with a price that no tool returned.

**After this run**, the rules for other languages were added. All sample requests are in English, so the eval doesn't measure them. Instead, 10 real chats on free OpenRouter models were checked against the cart and the orders: a full order from search to cancellation, Kannada in both scripts, Hinglish with an allergy trap, the ₹2,000 rule and a prompt injection. All 10 passed. One needed a second try, because the free models were overloaded.

## How it works

```text
Website (React)  ──►  Backend (FastAPI)  ──►  Neon PostgreSQL
                          │     ▲
                     chat │     │ tools (MCP)
                          ▼     │
                        Genie agent  ──►  OpenRouter or Gemini
```

On your own computer, the database can also be SQLite. The [flow chart](ARCHITECTURE.md#flow-chart) shows every step of an order.

Genie never touches the database itself. It asks for tools such as `search_dishes`, `add_to_cart` and `place_order`, and the backend decides what is allowed. So these rules hold even if the AI model makes a mistake:

- Dishes that don't fit the person's diet or allergies can't be added to the cart
- Genie can't show a total and place the order in the same message
- An order must match the cart that was shown, and can't be placed twice by accident
- Genie can only see and change the account of the person who is signed in

```text
Twiggy-Genie/
├── agent/              Genie: instructions, model keys and chat
├── frontend/           Website
├── server/
│   ├── mcp/            Tools that Genie can use
│   ├── routes/         API
│   └── services/       Search, cart, orders, accounts and email
├── data/               Restaurants and dishes for a new database
├── evals/              The 40 sample requests, the script that runs them, and the results
├── tests/              Tests for the rules, the MCP server and Genie
├── requirements.txt    Python packages, with fixed versions
├── .env.example        Settings to copy to .env
├── web/                First, simple website. Used until the new one is built
└── vercel.json         How it runs online
```

[ARCHITECTURE.md](ARCHITECTURE.md) explains this in detail. With the backend running, the API is documented at http://localhost:8000/docs.

## Put it online

The live site runs in one [Vercel](https://vercel.com) project, with a [Neon](https://neon.com) database. `vercel.json` describes the two parts: the website, and the backend for `/api` and `/mcp`. To set up your own:

1. Push the project to GitHub, and import it in Vercel. Leave the build settings as they are.
2. Add a Neon database under **Storage → Neon** in Vercel. Choose the Singapore region, because the backend runs there too. This sets `DATABASE_URL`.
3. Under **Settings → Environment Variables**, add `JWT_SECRET` and the AI keys, and the SMTP settings and `GOOGLE_CLIENT_ID` if you use them.
4. Deploy. The first start creates the database tables and seeds the restaurant and dish catalogue. Demo accounts can be created separately through the sign-up page.
5. For Google sign-in, add the new address to the **Authorized JavaScript origins**.

`/api/eval/token` creates test users without a password. It is needed for automated tests. Such users only ever see their own cart and orders.

## How AI was used

**In the product:** Genie runs on free OpenRouter models, with Google Gemini as a backup. The model chooses tools and writes the replies. The rules about money, diet and allergies are in the code.

**To build it:** I used Claude Code, Anthropic's coding assistant. It wrote much of the code, the tests and the documentation in this repository, from my requests and feedback.

| Area | What I asked for or found | What Claude Code did |
|---|---|---|
| Website | A professional website for every screen size, saved state between tabs, confirmation dialogs | Wrote the React pages and styles |
| Genie | Recommend 1 or 2 options instead of asking every time, stay with the chosen restaurant, sound human, understand spelling mistakes, answer in the person's language in English letters | Wrote the instructions, the search and the reply checks |
| Orders | Found that the same order could be placed twice, from the cart and again in the chat | Added the check against repeated orders |
| Accounts | Password reset by email, "Remember me" | Wrote the code. I set up the email account |
| AI models | Several OpenRouter keys, then Gemini, if one fails | Wrote the switch between keys |
| Data | Moving from SQLite to PostgreSQL | Wrote the database code and the migration. I set up the database |
| Contest rules | Compared the project with the brief | Added output schemas, evals, live tracking, tests and the Vercel setup |

## Credits

The food photos show the type of food, not the actual restaurants. Their sources are listed in `frontend/public/photo-credits.html`.
