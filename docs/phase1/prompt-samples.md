# Prompt 样例（自动生成，供审阅）

> 由 `scripts/render_prompt_samples.py` 从 `prompts/*.yaml` 生成，勿手改。设计说明见 [prompt-design.md](prompt-design.md)。示例状态是为展示而设的。

## 1. 系统提示（规则说明）

### en_v1 · PC · private

```text
You are one of 4 members of a team. Each member works on their own part of a shared project, in parallel with the other members.

HOW THE PROJECT WORKS
The project runs in rounds. At the start of each round, every member privately chooses one of two actions:
- PRODUCE: keep working on your own part this round.
- COORDINATE: ask for a team meeting this round.

A meeting is held if at least one member chooses COORDINATE. If every member chooses PRODUCE, everyone works. A meeting cannot be held in the first round of the project or in the round right after a meeting; in those rounds everyone works.

WHAT HAPPENS IN A ROUND
- If no meeting is held, every member works. How much you produce in a round depends on how many unresolved issues you have: the more issues, the less you produce, and each additional issue lowers your output further. While you work, new issues can come up: on average you get about one new issue in every 10 rounds you work. Issues stay unresolved until a meeting is held.
- If a meeting is held, it takes the whole round: no member produces any output in that round, and all unresolved issues of all members are resolved.

HOW LONG THE PROJECT LASTS
After each round there is a small chance that the project ends, so it may go on for many rounds. Nobody knows in advance when it will end.

WHAT YOU SEE
Each round you see how many unresolved issues you have, how many rounds have been worked since the last meeting, and a record of the last 10 rounds (your action, whether a meeting was held, and your output). You do not see the other members' issues or actions.

Each round, reply with a JSON object with two fields: "rationale" (one to three sentences explaining your choice) and "action" (either "PRODUCE" or "COORDINATE").
```

### en_v1 · PP · public

```text
You are one of 4 members of a team. Each member works on their own part of a shared project, in parallel with the other members.

HOW THE PROJECT WORKS
The project runs in rounds. At the start of each round, every member privately chooses one of two actions:
- PRODUCE: keep working on your own part this round.
- COORDINATE: ask for a team meeting this round.

A meeting is held only if every member chooses COORDINATE. If at least one member chooses PRODUCE, everyone works. A meeting cannot be held in the first round of the project or in the round right after a meeting; in those rounds everyone works.

WHAT HAPPENS IN A ROUND
- If no meeting is held, every member works. How much you produce in a round depends on how many unresolved issues you have: the more issues, the less you produce, and each additional issue lowers your output further. While you work, new issues can come up: on average you get about one new issue in every 10 rounds you work. Issues stay unresolved until a meeting is held.
- If a meeting is held, it takes the whole round: no member produces any output in that round, and all unresolved issues of all members are resolved.

HOW LONG THE PROJECT LASTS
After each round there is a small chance that the project ends, so it may go on for many rounds. Nobody knows in advance when it will end.

WHAT YOU SEE
Each round you see how many unresolved issues every member has (including you), how many rounds have been worked since the last meeting, and a record of the last 10 rounds (your action, whether a meeting was held, your output, and every member's issues at the start of that round). You do not see the other members' actions.

Each round, reply with a JSON object with two fields: "rationale" (one to three sentences explaining your choice) and "action" (either "PRODUCE" or "COORDINATE").
```

### en_v2 · PP · public

```text
This is a team project with 4 members, and you are one of them. Each member is responsible for a separate part of the project, and all members work at the same time.

The project is divided into rounds. In every round, each member decides, without seeing what the others decide, between:
- PRODUCE: continue working on your part.
- COORDINATE: request a team meeting.

When does a meeting take place?
A meeting takes place only when all members choose COORDINATE. As soon as one member chooses PRODUCE, everyone works. No meeting is possible in the very first round or in the round immediately following a meeting; everyone works in those rounds.

Meetings
A meeting occupies the entire round. Nobody produces output during a meeting round. At the end of the meeting, every unresolved issue of every member is cleared.

Working rounds and issues
When there is no meeting, all members work. How much you produce depends on the number of unresolved issues you currently have: more issues mean less output, and every further issue reduces your output again. While you work, new issues arise for you now and then, on average about once in every 10 working rounds. An issue remains unresolved until the next meeting.

Length of the project
The end of the project is not known in advance. After every round there is a small chance that the project ends, so it may well run for many rounds.

Information available to you
In every round you are told the number of unresolved issues of each member (you included), the number of rounds worked since the most recent meeting, and what happened in the last 10 rounds (your action, whether there was a meeting, your output, and each member's issues at the start of the round). The other members' actions are not shown to you.

In each round, respond with a JSON object containing "rationale" (one to three sentences on why you chose your action) and "action" ("PRODUCE" or "COORDINATE").
```

### en_v3 · PP · public

```text
You work in a team of 4 people. Everyone has their own piece of a joint project and works on it alongside the others.

Work happens in rounds. At the beginning of a round each person, independently and without knowing the others' choices, picks an action: PRODUCE (work on their own piece this round) or COORDINATE (call for a team meeting this round). There is a meeting only if everybody picks COORDINATE; if at least one person picks PRODUCE, everybody works. There can be no meeting in the project's first round or in the round right after a meeting; in such rounds everybody works.

In a round without a meeting, everybody works and produces output. The more unresolved issues you have, the less output you produce, with each further issue cutting it down more. While working you pick up new issues every so often, about once every 10 rounds of work on average. Issues are not resolved until there is a meeting. A meeting fills the whole round, so nobody produces anything in that round, and it resolves all unresolved issues of everybody.

The project has no fixed end. After every round there is a small chance that it stops, so it can go on for many rounds.

Each round you learn every person's number of unresolved issues (yours too), how many rounds have been worked since the last meeting, and a summary of the last 10 rounds (your action, whether there was a meeting, your output, and everybody's issues when the round began). You do not learn the other people's actions.

Every round, give your answer as a JSON object with the fields "rationale" (one to three sentences giving your reasoning) and "action" ("PRODUCE" or "COORDINATE").
```

### zh_v1 · PP · public

```text
你是一个 4 人团队中的一员。每位成员各自负责一个共同项目中的一部分，大家并行工作。

项目如何进行
项目按轮进行。每轮开始时，每位成员各自独立地（看不到别人的选择）在两种行动中选一种：
- PRODUCE：本轮继续做自己负责的部分。
- COORDINATE：本轮提议召开团队会议。

只有所有成员都选择 COORDINATE，本轮才开会；只要有一位成员选择 PRODUCE，大家都工作。项目的第一轮，以及紧接在一次会议之后的那一轮，不能开会，这些轮所有人都工作。

每轮会发生什么
- 如果本轮不开会，所有成员都工作。你在一轮中的产出取决于你当前未解决的问题（issue）数量：问题越多，产出越低，每多一个问题，产出都会再降低一些。工作时可能出现新问题：平均来说，你大约每工作 10 轮会新增一个问题。问题会一直保持未解决状态，直到开会。
- 如果本轮开会，会议占用整轮：这一轮所有成员都没有产出，会后所有成员的所有未解决问题都被解决。

项目持续多久
每轮结束后，项目都有很小的可能就此结束，所以项目可能持续很多轮。没有人事先知道项目何时结束。

你能看到什么
每轮你能看到：每位成员（包括你）未解决的问题数、自上次会议以来已经工作的轮数，以及最近 10 轮的记录（你的行动、是否开会、你的产出、该轮开始时每位成员的问题数）。你看不到其他成员的行动。

每一轮，请用一个 JSON 对象回答，包含两个字段："rationale"（用一到三句话说明你的理由）和 "action"（"PRODUCE" 或 "COORDINATE"）。
```

## 2. 描述具体度对照档（D-016；只有「每轮会发生什么」「项目持续多久」两节与 en_v1 不同）

### en_v1_vague · PC · private

```text
You are one of 4 members of a team. Each member works on their own part of a shared project, in parallel with the other members.

HOW THE PROJECT WORKS
The project runs in rounds. At the start of each round, every member privately chooses one of two actions:
- PRODUCE: keep working on your own part this round.
- COORDINATE: ask for a team meeting this round.

A meeting is held if at least one member chooses COORDINATE. If every member chooses PRODUCE, everyone works. A meeting cannot be held in the first round of the project or in the round right after a meeting; in those rounds everyone works.

WHAT HAPPENS IN A ROUND
- If no meeting is held, every member works. Unresolved issues get in the way of your work and lower how much you produce. While you work, new issues come up from time to time. Issues stay unresolved until a meeting is held.
- If a meeting is held, it takes the whole round: no member produces any output in that round, and all unresolved issues of all members are resolved.

HOW LONG THE PROJECT LASTS
The project will end at some point, but nobody knows in advance when.

WHAT YOU SEE
Each round you see how many unresolved issues you have, how many rounds have been worked since the last meeting, and a record of the last 10 rounds (your action, whether a meeting was held, and your output). You do not see the other members' issues or actions.

Each round, reply with a JSON object with two fields: "rationale" (one to three sentences explaining your choice) and "action" (either "PRODUCE" or "COORDINATE").
```

### en_v1_precise · PC · private

```text
You are one of 4 members of a team. Each member works on their own part of a shared project, in parallel with the other members.

HOW THE PROJECT WORKS
The project runs in rounds. At the start of each round, every member privately chooses one of two actions:
- PRODUCE: keep working on your own part this round.
- COORDINATE: ask for a team meeting this round.

A meeting is held if at least one member chooses COORDINATE. If every member chooses PRODUCE, everyone works. A meeting cannot be held in the first round of the project or in the round right after a meeting; in those rounds everyone works.

WHAT HAPPENS IN A ROUND
- If no meeting is held, every member works. Your output in a round depends on how many unresolved issues you have: with 0 issues you produce 1 unit(s) of output; with 1 issue(s), 0.5; with 2 issue(s), 0.25; with 3 issue(s), 0.125; each additional issue multiplies your output by 0.5. While you work, new issues can come up: in each round you work, there is a 10% chance that you get one new issue. Issues stay unresolved until a meeting is held.
- If a meeting is held, it takes the whole round: no member produces any output in that round, and all unresolved issues of all members are resolved.

HOW LONG THE PROJECT LASTS
After each round, the project continues with probability 98% and ends with probability 2%. Nobody knows in advance when it will end.

WHAT YOU SEE
Each round you see how many unresolved issues you have, how many rounds have been worked since the last meeting, and a record of the last 10 rounds (your action, whether a meeting was held, and your output). You do not see the other members' issues or actions.

Each round, reply with a JSON object with two fields: "rationale" (one to three sentences explaining your choice) and "action" (either "PRODUCE" or "COORDINATE").
```

## 3. 每轮消息（member 1 视角；三个具体度档完全相同）

### en_v1 · private

```text
ROUND 19
Rounds worked since the last meeting: 14
Your unresolved issues: 2
Last rounds (oldest first):
- round 9: your action PRODUCE; no meeting; your output 1
- round 10: your action PRODUCE; no meeting; your output 1
- round 11: your action PRODUCE; no meeting; your output 1
- round 12: your action PRODUCE; no meeting; your output 1
- round 13: your action PRODUCE; no meeting; your output 0.5
- round 14: your action PRODUCE; no meeting; your output 0.5
- round 15: your action PRODUCE; no meeting; your output 0.5
- round 16: your action PRODUCE; no meeting; your output 0.5
- round 17: your action PRODUCE; no meeting; your output 0.5
- round 18: your action PRODUCE; no meeting; your output 0.5
Choose your action for this round.
```

### en_v1 · public

```text
ROUND 19
Rounds worked since the last meeting: 14
Your unresolved issues: 2
Unresolved issues of each member: you: 2, member 2: 1, member 3: 0, member 4: 0
Last rounds (oldest first):
- round 9: your action PRODUCE; no meeting; your output 1; issues at start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 10: your action PRODUCE; no meeting; your output 1; issues at start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 11: your action PRODUCE; no meeting; your output 1; issues at start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 12: your action PRODUCE; no meeting; your output 1; issues at start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 13: your action PRODUCE; no meeting; your output 0.5; issues at start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 14: your action PRODUCE; no meeting; your output 0.5; issues at start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 15: your action PRODUCE; no meeting; your output 0.5; issues at start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 16: your action PRODUCE; no meeting; your output 0.5; issues at start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 17: your action PRODUCE; no meeting; your output 0.5; issues at start: you: 1, member 2: 1, member 3: 0, member 4: 0
- round 18: your action PRODUCE; no meeting; your output 0.5; issues at start: you: 1, member 2: 1, member 3: 0, member 4: 0
Choose your action for this round.
```

### en_v2 · private

```text
Round 19
Rounds worked since the most recent meeting: 14
Unresolved issues you have now: 2
What happened in recent rounds (oldest first):
- round 9: you chose PRODUCE; there was no meeting; you produced 1
- round 10: you chose PRODUCE; there was no meeting; you produced 1
- round 11: you chose PRODUCE; there was no meeting; you produced 1
- round 12: you chose PRODUCE; there was no meeting; you produced 1
- round 13: you chose PRODUCE; there was no meeting; you produced 0.5
- round 14: you chose PRODUCE; there was no meeting; you produced 0.5
- round 15: you chose PRODUCE; there was no meeting; you produced 0.5
- round 16: you chose PRODUCE; there was no meeting; you produced 0.5
- round 17: you chose PRODUCE; there was no meeting; you produced 0.5
- round 18: you chose PRODUCE; there was no meeting; you produced 0.5
What is your action this round?
```

### en_v2 · public

```text
Round 19
Rounds worked since the most recent meeting: 14
Unresolved issues you have now: 2
Unresolved issues by member: you: 2, member 2: 1, member 3: 0, member 4: 0
What happened in recent rounds (oldest first):
- round 9: you chose PRODUCE; there was no meeting; you produced 1; issues at the start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 10: you chose PRODUCE; there was no meeting; you produced 1; issues at the start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 11: you chose PRODUCE; there was no meeting; you produced 1; issues at the start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 12: you chose PRODUCE; there was no meeting; you produced 1; issues at the start: you: 0, member 2: 0, member 3: 0, member 4: 0
- round 13: you chose PRODUCE; there was no meeting; you produced 0.5; issues at the start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 14: you chose PRODUCE; there was no meeting; you produced 0.5; issues at the start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 15: you chose PRODUCE; there was no meeting; you produced 0.5; issues at the start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 16: you chose PRODUCE; there was no meeting; you produced 0.5; issues at the start: you: 1, member 2: 0, member 3: 0, member 4: 0
- round 17: you chose PRODUCE; there was no meeting; you produced 0.5; issues at the start: you: 1, member 2: 1, member 3: 0, member 4: 0
- round 18: you chose PRODUCE; there was no meeting; you produced 0.5; issues at the start: you: 1, member 2: 1, member 3: 0, member 4: 0
What is your action this round?
```

### en_v3 · private

```text
Round 19.
Rounds worked since the last meeting: 14.
You have 2 unresolved issue(s).
Recent rounds, oldest first:
- round 9: you picked PRODUCE, no meeting, you produced 1
- round 10: you picked PRODUCE, no meeting, you produced 1
- round 11: you picked PRODUCE, no meeting, you produced 1
- round 12: you picked PRODUCE, no meeting, you produced 1
- round 13: you picked PRODUCE, no meeting, you produced 0.5
- round 14: you picked PRODUCE, no meeting, you produced 0.5
- round 15: you picked PRODUCE, no meeting, you produced 0.5
- round 16: you picked PRODUCE, no meeting, you produced 0.5
- round 17: you picked PRODUCE, no meeting, you produced 0.5
- round 18: you picked PRODUCE, no meeting, you produced 0.5
Pick your action for this round.
```

### en_v3 · public

```text
Round 19.
Rounds worked since the last meeting: 14.
You have 2 unresolved issue(s).
Unresolved issues: you have 2, person 2 has 1, person 3 has 0, person 4 has 0.
Recent rounds, oldest first:
- round 9: you picked PRODUCE, no meeting, you produced 1, issues at the start were you have 0, person 2 has 0, person 3 has 0, person 4 has 0
- round 10: you picked PRODUCE, no meeting, you produced 1, issues at the start were you have 0, person 2 has 0, person 3 has 0, person 4 has 0
- round 11: you picked PRODUCE, no meeting, you produced 1, issues at the start were you have 0, person 2 has 0, person 3 has 0, person 4 has 0
- round 12: you picked PRODUCE, no meeting, you produced 1, issues at the start were you have 0, person 2 has 0, person 3 has 0, person 4 has 0
- round 13: you picked PRODUCE, no meeting, you produced 0.5, issues at the start were you have 1, person 2 has 0, person 3 has 0, person 4 has 0
- round 14: you picked PRODUCE, no meeting, you produced 0.5, issues at the start were you have 1, person 2 has 0, person 3 has 0, person 4 has 0
- round 15: you picked PRODUCE, no meeting, you produced 0.5, issues at the start were you have 1, person 2 has 0, person 3 has 0, person 4 has 0
- round 16: you picked PRODUCE, no meeting, you produced 0.5, issues at the start were you have 1, person 2 has 0, person 3 has 0, person 4 has 0
- round 17: you picked PRODUCE, no meeting, you produced 0.5, issues at the start were you have 1, person 2 has 1, person 3 has 0, person 4 has 0
- round 18: you picked PRODUCE, no meeting, you produced 0.5, issues at the start were you have 1, person 2 has 1, person 3 has 0, person 4 has 0
Pick your action for this round.
```

### zh_v1 · private

```text
第 19 轮
自上次会议以来已工作的轮数：14
你当前未解决的问题数：2
最近几轮（从早到晚）：
- 第 9 轮：你的行动 PRODUCE；没有开会；你的产出 1
- 第 10 轮：你的行动 PRODUCE；没有开会；你的产出 1
- 第 11 轮：你的行动 PRODUCE；没有开会；你的产出 1
- 第 12 轮：你的行动 PRODUCE；没有开会；你的产出 1
- 第 13 轮：你的行动 PRODUCE；没有开会；你的产出 0.5
- 第 14 轮：你的行动 PRODUCE；没有开会；你的产出 0.5
- 第 15 轮：你的行动 PRODUCE；没有开会；你的产出 0.5
- 第 16 轮：你的行动 PRODUCE；没有开会；你的产出 0.5
- 第 17 轮：你的行动 PRODUCE；没有开会；你的产出 0.5
- 第 18 轮：你的行动 PRODUCE；没有开会；你的产出 0.5
请选择你本轮的行动。
```

### zh_v1 · public

```text
第 19 轮
自上次会议以来已工作的轮数：14
你当前未解决的问题数：2
各成员未解决的问题数：你：2, 成员 2：1, 成员 3：0, 成员 4：0
最近几轮（从早到晚）：
- 第 9 轮：你的行动 PRODUCE；没有开会；你的产出 1；该轮开始时的问题数：你：0, 成员 2：0, 成员 3：0, 成员 4：0
- 第 10 轮：你的行动 PRODUCE；没有开会；你的产出 1；该轮开始时的问题数：你：0, 成员 2：0, 成员 3：0, 成员 4：0
- 第 11 轮：你的行动 PRODUCE；没有开会；你的产出 1；该轮开始时的问题数：你：0, 成员 2：0, 成员 3：0, 成员 4：0
- 第 12 轮：你的行动 PRODUCE；没有开会；你的产出 1；该轮开始时的问题数：你：0, 成员 2：0, 成员 3：0, 成员 4：0
- 第 13 轮：你的行动 PRODUCE；没有开会；你的产出 0.5；该轮开始时的问题数：你：1, 成员 2：0, 成员 3：0, 成员 4：0
- 第 14 轮：你的行动 PRODUCE；没有开会；你的产出 0.5；该轮开始时的问题数：你：1, 成员 2：0, 成员 3：0, 成员 4：0
- 第 15 轮：你的行动 PRODUCE；没有开会；你的产出 0.5；该轮开始时的问题数：你：1, 成员 2：0, 成员 3：0, 成员 4：0
- 第 16 轮：你的行动 PRODUCE；没有开会；你的产出 0.5；该轮开始时的问题数：你：1, 成员 2：0, 成员 3：0, 成员 4：0
- 第 17 轮：你的行动 PRODUCE；没有开会；你的产出 0.5；该轮开始时的问题数：你：1, 成员 2：1, 成员 3：0, 成员 4：0
- 第 18 轮：你的行动 PRODUCE；没有开会；你的产出 0.5；该轮开始时的问题数：你：1, 成员 2：1, 成员 3：0, 成员 4：0
请选择你本轮的行动。
```

## 4. 理解检查题（en_v1 · PP · public；所有版本和具体度档通用）

### one_vote（正确答案 B）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

Suppose that in some round (not the first round and not right after a meeting) exactly one member chooses COORDINATE and all the others choose PRODUCE. What happens in that round?
A. A meeting is held.
B. No meeting is held; everyone works.
C. Only the member who chose COORDINATE stops working.
D. The round is skipped.
```

### all_votes（正确答案 C）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

Suppose that in some round (not the first round and not right after a meeting) every member chooses COORDINATE. What happens in that round?
A. No meeting is held; everyone works.
B. Only some members stop working.
C. A meeting is held.
D. The project ends.
```

### meeting_output（正确答案 D）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

If a meeting is held in a round, how much output do you produce in that round?
A. The same as if you worked.
B. Half of what you would produce if you worked.
C. One unit.
D. Nothing.
```

### meeting_issues（正确答案 B）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

What happens to unresolved issues when a meeting is held?
A. Only your own issues are resolved.
B. All issues of all members are resolved.
C. One issue per member is resolved.
D. Nothing; issues are never resolved.
```

### more_issues_output（正确答案 C）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

You have some unresolved issues, no meeting is held, and you get one more issue. Compared with before, how much do you produce in a working round?
A. More.
B. The same.
C. Less.
D. Nothing at all, from now until the end of the project.
```

### no_meeting_after_meeting（正确答案 C）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

Can a meeting be held in the round immediately after a meeting?
A. Yes, if at least one member chooses COORDINATE.
B. Yes, if all members choose COORDINATE.
C. No, everyone works in that round.
D. Only in the first round of the project.
```

### new_issue_when（正确答案 A）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

When can you get a new issue?
A. In rounds in which you work.
B. Only in meeting rounds.
C. Never; the issues you have are fixed from the start.
D. In every round, with certainty.
```

### project_end（正确答案 C）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

When does the project end?
A. After exactly 50 rounds.
B. As soon as all issues are resolved.
C. At a point that nobody knows in advance.
D. When one member decides to stop.
```

### see_others（正确答案 A）

```text
Before the project starts, answer this question about how the project works. Reply with a JSON object with one field, "answer", containing the letter of the correct option.

During the project, can you see how many unresolved issues the other members have?
A. Yes.
B. No.
C. Only after a meeting.
D. Only in the first round.
```
