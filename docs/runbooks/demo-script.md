# Demo script for a project review

Preparation: start the stack and run `python -m app.db.seed --demo`.

1. Sign in as **Asha (Analyst)**. Create a fictional case and upload `email.txt`,
   `sign_in.csv` and `network.jsonl` from `backend/tests/fixtures/demo/`. Point out the
   parse summary. `sign_in_bad_rows.csv` shows rejected rows with reasons.
2. Run the **time-window baseline**. On the Graph tab, all three events are linked.
3. Run **verified**. Select E1–E2: the evidence against it (different accounts, no alias),
   with the original records beside it. E2–E3 is supported by matching session and device.
   The email is still a high-severity finding on the Overview tab.
4. Open the **"no session IDs"** demo case. E2–E3 is now *insufficient evidence*, and
   "What is unknown" names the missing session IDs. The earlier run remains in the run selector.
5. Sign in as **Ravi (Reviewer)** in another browser. Record a decision on E1–E2, reload,
   and export the HTML report: the system status and the human decision appear side by side.
6. Open **Evaluation**: verification brings the false-positive rate from 100% to 0% on the
   held-out split, but recall falls to 60%. The *missing session* and *email then
   sign-in* families explain the misses.
