Set Shell "bash"
Set Width 1264
Set Height 640
Set Padding 18
Set FontSize 17
Set Framerate 15
Set CursorBlink false
Set TypingSpeed 40ms
Set Theme "Catppuccin Mocha"

Env DEV_HARNESS_NO_NOTIFY "1"
Env GIT_CONFIG_GLOBAL "/dev/null"
Env GIT_PAGER "cat"

Hide
Type@1ms "unset NO_COLOR && DEMO=$(python3 docs/demo/setup_demo.py) || exit 1"
Enter
Type@1ms "export PATH=$DEMO/bin:$PWD/.venv/bin:$PATH XDG_CONFIG_HOME=$DEMO/config XDG_STATE_HOME=$DEMO"
Enter
Type@1ms "RUNS=$XDG_STATE_HOME/dev-harness"
Enter
Type@1ms "cd $DEMO/demo-app && PS1='\[\e[1;32m\]\W $\[\e[0m\] '"
Enter
Wait /demo-app \$/
Ctrl+L
