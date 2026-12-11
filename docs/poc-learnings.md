# Homeance: POC Challenges, 2026 Tech Research & Learnings

## 1. The Product Promise & POC Challenge

Most chore apps get deleted pretty quickly because setting them up feels like another chore on the list. Couples end up spending twenty minutes typing in tasks, guessing how long everything takes, and still arguing about who did more. That is the exact problem Homeance wants to fix:

> **Less mental load, fewer arguments and better rewards with almost no setup and privacy built in.**
> Start with a fair 50/50 split, then use an intelligent fairness algorithm to balance chores based on time, effort, and personal preferences.
> **Less inputs. Less admin. More fairness. More time together.**

Our technical challenge in Sprint 5 was proving we can actually deliver on this promise to reduce arguments whilst also using 2026 technology trends, without turning a calm household app into a messy app or forcing couples to set up everything by hand on Day 1.

![Clear Problem and 2026 Tech Trends](images/problem-and-goal.jpg)

## 2. 2026 Technologies We Researched

We looked at emerging trends from the *Gartner Top Strategic Technology Trends 2026* report and tested each one against a simple question: does it actually reduce mental load at home or is it just another extra hype?

- **Mathematical Optimisation (Chosen for POC):** Instead of guessing or using AI, we built Homeance around computational social choice:
  - **Kajibuntan Weighted Envy-Freeness up to One Chore (WEF1):** A fair division algorithm that lines chores up by how much each person minds them and finds a balanced split where neither partner wants to trade lists after ignoring at most one chore, even if someone has a busy week.
  - **Exponential Moving Average (EMA):** A simple smart memory time-learning formula (`70% old estimate + 30% actual time`) that remembers past times and gently blends in each new completion. So Homeance learns couples' home automatically without questions, with zero Machine Learning, zero LLMs, zero API costs and full privacy according to GDPR rules. 
  - **Eurostat Harmonised European Time Use Surveys (HETUS) Belgium 2024 (`tus_00age`):** Official Belgian time-use statistics that pre-fill realistic chore durations on Day 1 so couples do not have to guess from scratch.
  Together it runs in under a millisecond, keeps household data private and needs almost zero setup.
- **Cooperative Gamification (Chosen for POC):** Instead of turning housework into a competitive scoreboard, our Joy Jar and Spinning Wheel rewards make couples work together towards shared rewards rather than making couples compete with each other as other apps do.
- **Generative UI (Not Selected):** We also looked into this new technology, but it's not needed for our case.
- **Domain-Specific Language Models (DSLMs) & Multi-Agent Systems (MAS) (Not Selected for v1):** Useful for big enterprise workflows, but way too heavy for a two-person flat where clear maths is faster, cheaper and easier to trust.

![2026 Technology Trends Comparison](images/technology-trends.jpg)

## 3. How We Divided the Technical Work

To cover everything cleanly in two weeks, we split the technical design and POC across the team:

- **Information Architecture (Froso & Oliwia):** Mapped out the core entities, page tree, user flows and overall navigation across the app.
- **System & Production Architecture (Dmitry):** Designed the full target stack (Vue + Vite frontend, Node.js + Express backend, PostgreSQL on Neon), email-code login and partner invites, weekly auto-planning, push notifications (`OneSignal`, `FCM` or `Web Push`) and free-tier hosting options (Render vs Vercel).
- **FairShare Allocation Engine POC (Marianne):** Built and tested the `Chore allocation` POC module in Python, FastAPI and SQLite, covering the 17-room Belgian Eurostat catalogue, Week 1 50/50 split, EMA duration learning, Week 2 Kajibuntan WEF1 rebalance, turn-taking on mutually disliked chores, our 8-table database, `/poc` and `/docs` views and 7 automated tests.

![Homeance Technical Architecture](images/technical-architecture.png)

![Technical Design Diagram](images/technical-design-diagram.png)

![Architecture Details and Decisions](images/architecture-decisions.jpg)

## 4. POC Results & Learnings

### What worked well

Building a small POC first was a great call. Testing every endpoint live in Swagger UI (`/docs`) and our simple `/poc` page made it really fun and easy to see the whole 5-step flow working without waiting for the full frontend. Keeping our code in 4 clean layers also paid off, and all 7 automated tests pass.

Best of all, Kajibuntan actually worked! Belgian Eurostat data gave us realistic chores straight away on Day 1, EMA smoothly learned real chore times from Week 1 feedback, and Kajibuntan swapped disliked tasks and rotated chores both partners hate so Week 2 genuinely felt fairer and lighter for everyone.

### What was the hardest part during the POC (needs more attention later)

The trickiest part wasn't running the maths, it was explaining it simply. No couple wants to look at words like "disutility" or "Kajibuntan" after a long day at work. Turning `Enjoy 0.7x / Like 1.0x / Dislike 1.3x`, EMA memory and Kajibuntan into calm, plain English cards that couples immediately understand and trust still needs more UX work.

Free hosting also came with real limits. Render Free sleeps when idle and pauses background jobs, while Vercel has no always-on background loop and needs scheduled triggers for automatic weekly plans. Building in Python and FastAPI was also great for learning clean architecture, though it showed us that keeping a small team split across two backend languages slows everyone down.

### What needs further testing in the full app

A few product details are worth experimenting with next:
- **Push alerts & weekly triggers on free hosting:** Testing Web Push, OneSignal or Firebase Cloud Messaging plus automatic weekly plan jobs under free-tier sleep limits.
- **Pause, sickness & holiday modes:** Experimenting with how FairShare scales down or pauses chores when one partner is sick or away without throwing off the next week.
- **Multi-device sync on Neon PostgreSQL:** Testing live partner updates and invites when two phones share one hosted database.

### What won't work

The POC also made it clear what we should leave out.

First, we should not use Large Language Models (LLMs) or DSLMs to divide chores. An LLM predicts words, it doesn't do exact maths. Ask it twice and you'll get two schedules with different splits. It also costs money, takes seconds and sends private home data to outside servers. Our Kajibuntan logic runs locally in under a millisecond for free and gives the exact same fair answer every time.

Second, splitting chores by simple count won't work either. Giving each person four chores sounds equal until one person gets quick 5-minute jobs and the other gets 45-minute bathroom scrubbing.

Third, local SQLite won't work in production on serverless hosting. It is great for testing on a laptop, but serverless servers wipe local files on restart, so the real app needs hosted PostgreSQL on Neon.

For production, both our frontend and backend stay flexible. Because the FairShare engine sits in its own clean layer and talks over simple HTTPS and JSON, the team can choose Python with FastAPI or Node.js with Express on the backend, paired with Vue, React or Next.js on the frontend.
