Output docs/demo/review-publish.gif

Set Shell "bash"
Set FontSize 15
Set Width 1120
Set Height 680
Set Padding 18
Set TypingSpeed 55ms
Set Theme "Catppuccin Mocha"

Hide
Type "python3 docs/demo/setup_demo.py pr"
Enter
Sleep 1s
Type "export PATH=/tmp/dev-harness-demo/bin:$PWD/.venv/bin:$PATH"
Enter
Type "export XDG_CONFIG_HOME=/tmp/dev-harness-demo/config XDG_STATE_HOME=/tmp/dev-harness-demo/state DEV_HARNESS_NO_NOTIFY=1"
Enter
Type "cd /tmp/dev-harness-demo/demo-app && export PS1='$ '"
Enter
Type "clear"
Enter
Sleep 500ms
Show

Type "harness review --pr 42"
Enter
Sleep 5.5s

Type "sed -n '1,18p' $XDG_STATE_HOME/dev-harness/*/review.md"
Enter
Sleep 6s

Type "harness publish last"
Enter
Sleep 3s
Type "1"
Enter
Sleep 3s
Type "y"
Enter
Sleep 5s
