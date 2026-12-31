changed: The description of the shell says how several calls in one step run

They always ran one after another, and those after a call that took longer than its wait were not run. Now you are told so before it happens, and how to run things side by side: with & in one command that ends with `wait`, or with a wait of 0 for each call.
