# SPDX-License-Identifier: GPL-2.0-or-later
# Display the PPM produced by the emulated LCD controller.
set source [lindex $argv 0]
set initial [lindex $argv 1]
wm title . "Nikon Z50 | Booting firmware"
wm resizable . 0 0
image create photo lcd -width 720 -height 480
image create photo sourceLCD
set mirrored 0
set ready 0
proc drawFrame {} {
    global mirrored
    if {[image width sourceLCD]} {
        lcd copy sourceLCD -subsample [expr {$mirrored ? -1 : 1}] 1
    }
}
label .panel -image lcd -background black -borderwidth 0
pack .panel
if {$initial ne "" && ![catch {sourceLCD read $initial}]} {
    drawFrame
    wm title . "Nikon Z50 | Last saved LCD - booting"
} else {
    label .boot -text "Waiting for the first camera LCD frame..." -background black -foreground white
    place .boot -in .panel -relx 0.5 -rely 0.5 -anchor center
}
proc sendKey {key} {if {$::ready} {puts $key; flush stdout}}
frame .keys
foreach {name key} {MENU menu i i Up up Down down Left left Right right OK ok Shutter shutter REC rec} {
    button .keys.b$key -text $name -state disabled -command [list sendKey $key]
    pack .keys.b$key -side left -padx 2
}
pack .keys -pady 3
frame .keys2
foreach {name cmd} {Del delete Fn1 fn1 Fn2 fn2 ISO iso "Main-" "dial main -1" "Main+" "dial main 1" "Sub-" "dial sub -1" "Sub+" "dial sub 1"} {
    set id [regsub -all {[^a-zA-Z0-9]} $name _]
    button .keys2.b$id -text $name -state disabled -command [list sendKey $cmd]
    pack .keys2.b$id -side left -padx 2
}
pack .keys2 -pady 2
label .status -text "Status: booting..." -anchor w -relief sunken -padx 6
pack .status -fill x -pady 2
checkbutton .flip -text "Flip LCD horizontally" -variable mirrored -command drawFrame
pack .flip
foreach {symbol key} {Up up Down down Left left Right right Return ok Escape menu m menu i i d delete r rec space shutter} {
    bind . <$symbol> [list sendKey $key]
}
bind .panel <Button-1> {
    set x [expr {$mirrored ? 719-%x : %x}]
    sendKey "tap $x %y"
}
set previous ""
proc refresh {} {
    global source previous
    set dir [file dirname $source]
    set active [file exists [file join $dir input-ready]]
    if {$active != $::ready} {
        set ::ready $active
        foreach row {.keys .keys2} {
            foreach button [winfo children $row] {$button configure -state [expr {$active ? "normal" : "disabled"}]}
        }
    }
    set sfile [file join $dir status.txt]
    if {![catch {open $sfile r} sf]} {
        try {set st [string trim [read $sf]]} finally {close $sf}
        if {$st ne ""} {.status configure -text $st}
    }
    if {![catch {open $source rb} channel]} {
        try {set bytes [read $channel]} finally {close $channel}
        if {$bytes ne $previous && ![catch {sourceLCD configure -data $bytes -format ppm}]} {
            drawFrame
            set previous $bytes
            if {[winfo exists .boot]} {destroy .boot}
            wm title . "Nikon Z50 | Live LCD"
        }
    }
    after 150 refresh
}
refresh
