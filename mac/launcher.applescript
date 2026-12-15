on run
    set codePath to (POSIX path of (path to home folder)) & "Applications/.GameCareer/current/"
    try
        with timeout of 90 seconds
            do shell script "cd " & quoted form of codePath & " && exec backend/.venv/bin/python mac/manage.py launch"
        end timeout
    on error messageText
        display alert "GameCareer could not start" message (messageText & return & "Check ~/Library/Application Support/GameCareer/logs or run Install GameCareer.command again.") as critical
    end try
end run
