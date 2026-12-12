# Homeance: POC Challenges, 2026 Tech Research & Learnings

## 1. What is Homeance?

Homeance is a fair-sharing household chore app for romantic partners living together, making it easier to organize chores, balance responsibilities and spend more time together. With Homeance, couples can:
1. **Share the Load**: Both partners add household chores and set their preferences. Homeance brings everything together to create an adaptive weekly plan that works for both.
2. **Find a Fair Split**: Fairness is what both partners agree works best for them, not necessarily a 50/50 split. Balance chores around time, schedules, availability, effort and preferences. Swap tasks whenever plans change.
3. **Celebrate Together**: Turn shared effort into shared rewards, not competition. Track progress, work towards common goals and fill the Joy Jar with achievements. From a cosy date night to a meal-kit treat, celebrate everyday teamwork together.

## 2. The Product Promise & POC Challenge

Building Homeance has been a fun challenge because we're solving a problem many couples face at home: sharing household chores without turning everyday tasks into arguments. We want to make things fairer, reduce mental load and give couples more fun time together. But there are a few challenges we encountered along the way.

Getting a fair chore split isn't as simple as counting tasks. Some chores take five minutes, while others need much more time and effort whilst the mental load of remembering, planning and orgnizing everything is often goes unnoticed. Even when chores are physically shared, one partner may still carry most of the mental load. We needed an intelligent system that can help to solve it. We first explored using LLMs, but quickly realised that geenrating suggestions isn't the same as calculating a consistent and fair result. So we started building our own weighted algorithm.

When we tested our idea with users, we wanted to find out how could we make the user experience simpler with less input. No one wants to spend 20 mins adding chores, guessing how long everything takes and filling in long forms. Our research showed that most chore apps get deleted pretty quickly because setting them up and managing them feels like another chore on the list. Our main challenge was to make Homeance collect only the information it needs, ask less question, learn passively and turn all collected data into a useful weekly plan.

> **Less inputs. Less admin. More fairness. More time together.**

Lastly, we wanted to explore new technologies and 2026 trends. We decided to start with a simple 50/50 split in Week 1, then use an intelligent FairShare algorithm to learn from users over time and balance chores based on time, effort, and personal preferences. The challenge was to make the experience smarter without turning a calm household app into a complicated one or forcing couples to set everything up by hand on Day 1.


![Clear Problem and 2026 Tech Trends](images/problem-and-goal.jpg)

## 3. 2026 Technologies We Researched

We explored several new technologies from the *Gartner Top Strategic Technology Trends 2026* report and and asked one simple question: which ones actually make life easier for couples, and which ones would just add more complexity?

We first considered using an LLM to create a fair chore split, but quickly realized LLMs predicts words rather than doing precise mathematical calculations. Ask them twice and you get two different schedules, plus extra latency, API costs and privacy concerns. So we chose Mathematical Optimisation for our POC and built our own weighted fairness algorithm. 

Under the hood, we read several academic papers, took only the simplest proven ideas and threw away everything couples don't need in our app. So here's what we did:
- **From Kajibuntan**, we took the core engine: line chores up by who minds them least and slide one dividing cut. 
- **From Aziz et al. (2022) & Ebadian et al. (2022)**: We took the idea that whole chores can't be cut in half and disliked chores feel heavier than easy ones. In our UX, we mapped this onto 5 simple feeling taps — Enjoy it, Like it, Neutral, Rather skip it, Dislike it — scored as symmetric effort multipliers (0.7 / 0.85 / 1.0 / 1.15 / 1.3).
- **From Eurostat (HETUS Belgium):* we took chores names and their estimated average duration, but it is not household's real speed
- **From Brown (1956)**, we took Exponential Moving Average (EMA), a simple smart memory with zero AI (70% old + 30% actual time ) to smoothly adapt each chore's duration to a home's real speed without overreacting to one unusual day. In simple terms, if vacuuming usually takes 20 mins and one weired Sunday it took 50 min as you spilled flour everywhere, EMA trusts your past history (70%) more than one weird day (30%), so one crazy day can't ruin next week's plan.
- **From Wu, Zhang & Zhou(2023)*, we took WEF1 availability weights so the split stays mathematically fair even during a Busy or Vacation Week. For chores both partners hate, we automatically do rotations every week so nobody gets stuck with the worst job twice in a row.
- **We threw away**: heavy enterprise solvers and complex multi-person algorithms.

Alongside that, we chose Cooperative Gamification. Instead of making couples compete, our Joy Jar and Spinning Wheel turn shared progress into shared rewards they can enjoy together.

Ultimately, though, the biggest achievement was finding the right technology for the actual problem. We also explored Physical AI, Domain-Specific Language Models, Multi-Agent Systems, and Generative UI, and deliberately left them out because they added unnecessary complexity. Good technology should make the user experience simpler with less friction, not give couples another thing to manage. Technology should solve real problems, not just be fashionable.

![2026 Technology Trends Comparison](images/technology-trends.jpg)

## 4. How We Divided the Technical Work

To cover everything cleanly in two weeks, we split the technical design and POC across the team:

- **Information Architecture (Froso & Oliwia):** Mapped out the core entities, page tree, user flows and overall navigation across the app.
- **System & Production Architecture (Dmitry):** Designed the full target stack (Vue + Vite frontend, Node.js + Express backend, PostgreSQL on Neon), email-code login and partner invites, weekly auto-planning, push notifications (`OneSignal`, `FCM` or `Web Push`) and free-tier hosting options (Render vs Vercel).
- **FairShare Allocation Engine POC (Marianne):** Built and tested the `Chore allocation` POC module in Python, FastAPI and SQLite, covering the 17-room Belgian Eurostat catalogue, Week 1 50/50 split, EMA duration learning, Week 2 Kajibuntan WEF1 rebalance, turn-taking on mutually disliked chores, our 8-table database, `/poc` and `/docs` views and 7 automated tests.

![Homeance Technical Architecture](images/technical-architecture.png)

![Technical Design Diagram](images/technical-design-diagram.png)

![Architecture Details and Decisions](images/architecture-decisions.jpg)

## 5. POC Results & Learnings

### What worked well

Building a small POC first was a great call. Testing every endpoint live in Swagger UI (`/docs`) and our simple `/poc` page made it really fun and easy to see the whole 5-step flow working without waiting for the full frontend. Keeping our code in 4 clean layers also paid off, and all 7 automated tests pass.

Best of all, Kajibuntan actually worked! Belgian Eurostat data gave us realistic chores straight away on Day 1, EMA smoothly learned real chore times from Week 1 feedback, and Kajibuntan swapped disliked tasks and rotated chores both partners hate so Week 2 genuinely felt fairer and lighter for everyone.

### What was the hardest part during the POC 

The trickiest part wasn't running the maths, it was explaining it simply. No couple wants to look at words like "disutility" or "Kajibuntan" after a long day at work. Turning `Enjoy it 0.7x / Like it 0.85x / Neutral 1.0x / Rather skip it 1.15x / Dislike it 1.3x`, EMA memory and Kajibuntan into calm, plain English cards that couples immediately understand and trust still needs more UX work.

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
