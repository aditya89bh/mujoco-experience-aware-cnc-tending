# The CNC machine's controller state, stamped with simulated time.
builtin_interfaces/Time stamp
string state           # idle, ready_for_loading, loaded, clamped, machining, ...
string fault           # empty unless the machine is in fault
float64 machined_s     # machining time accumulated for the clamped part
float64 door_position_m
float64 jaw_position_m
