Output docs/demo/review-publish.gif
Source docs/demo/setup.tape

Type@1ms "harness review --pr 42"
Enter
Wait+Screen /Running reviewer/
Show
Wait /demo-app \$/
Sleep 1.5s

Ctrl+L
Type "sed -n '13,27p' $RUNS/*/review.md | python -m rich.markdown -y -"
Enter
Wait /demo-app \$/
Sleep 5s

Type "harness publish last"
Enter
Wait /Choose a review/
Sleep 1s
Type "1"
Enter
Wait /Create pending review/
Sleep 2s
Type "y"
Enter
Wait /demo-app \$/
Sleep 3s
