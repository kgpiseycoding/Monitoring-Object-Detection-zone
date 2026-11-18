on run
	set launcherPath to POSIX path of (path to me)
	set scriptPath to launcherPath & "Contents/Resources/start_monitoring.sh"
	tell application "Terminal"
		activate
		do script "/bin/bash " & quoted form of scriptPath
	end tell
end run
