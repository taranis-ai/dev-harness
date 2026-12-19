Output docs/demo/fix-followup.gif

Set Shell "bash"
Set FontSize 15
Set Width 1120
Set Height 680
Set Padding 18
Set TypingSpeed 55ms
Set Theme "Catppuccin Mocha"

Hide
Type "python3 docs/demo/setup_demo.py local"
Enter
Sleep 1s
Type "export PATH=/tmp/dev-harness-demo/bin:$PWD/.venv/bin:$PATH"
Enter
Type "export XDG_CONFIG_HOME=/tmp/dev-harness-demo/config XDG_STATE_HOME=/tmp/dev-harness-demo/state DEV_HARNESS_NO_NOTIFY=1"
Enter
Type "cd /tmp/dev-harness-demo/demo-app && export PS1='$ '"
Enter
Type "harness review --base main >/dev/null"
Enter
Sleep 3s
Type "RUN_ID=$(basename $(ls -d $XDG_STATE_HOME/dev-harness/*))"
Enter
Type "clear"
Enter
Sleep 500ms
Show

Type "harness fix $RUN_ID"
Enter
Sleep 5.5s

Type "git apply $XDG_STATE_HOME/dev-harness/$RUN_ID/fixes/*/fix.patch && git diff"
Enter
Sleep 5.5s

Type "harness review --follow-up $RUN_ID --no-triage"
Enter
Sleep 5s

Type "sed -n '1,15p' $(ls -td $XDG_STATE_HOME/dev-harness/* | head -n 1)/review.md"
Enter
Sleep 6s
