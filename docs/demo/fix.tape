Output docs/demo/fix-followup.gif
Source docs/demo/setup.tape

Type@1ms "git switch feat/session-expiry && harness review --base main >/dev/null"
Enter
Wait /demo-app \$/
Type@1ms "RUN_ID=$(basename $RUNS/*)"
Enter
Ctrl+L

Type@1ms "head -n 13 $RUNS/$RUN_ID/review.md | python -m rich.markdown -y -"
Enter
Wait /demo-app \$/
Show
Sleep 2s
Type "harness fix $RUN_ID"
Enter
Wait /demo-app \$/
Sleep 1.5s

Ctrl+L
Type "git apply $RUNS/$RUN_ID/fixes/*/fix.patch && git diff"
Enter
Wait /demo-app \$/
Sleep 4s

Ctrl+L
Type "harness review --follow-up $RUN_ID --no-triage"
Enter
Wait /demo-app \$/
Sleep 1s

Type "head -n 9 $(ls -td $RUNS/* | head -1)/review.md | python -m rich.markdown -"
Enter
Wait /demo-app \$/
Sleep 4s
