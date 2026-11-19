on run
	set launcherPath to POSIX path of (path to me)
	set scriptPath to launcherPath & "Contents/Resources/start_monitoring.sh"
	set logDir to POSIX path of (path to home folder) & "Library/Logs/Live Monitoring"
	set logPath to logDir & "/launcher.log"
	do shell script "/bin/mkdir -p " & quoted form of logDir
	set shellCommand to "export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin; /bin/bash " & quoted form of scriptPath & " >> " & quoted form of logPath & " 2>&1 < /dev/null"
	do shell script "(" & shellCommand & ") >/dev/null 2>&1 < /dev/null &"
end run
