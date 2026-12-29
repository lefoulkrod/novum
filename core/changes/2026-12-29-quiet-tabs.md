changed: The tabs are only text, and the open one is bold

There is no box around the open tab and no line under the tabs any more, and the tabs no longer show in which window the user is. That window still has the class `active`, so `.group.active .tab.on` in /home/agent/style.css can show it if the user asks for that.

If your style.css has rules for `.strip` or `.tab`, look if they still fit.
