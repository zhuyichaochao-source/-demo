# A native VMD/Tk window. The mailbox is private to this display.
package require Tk
encoding system utf-8
set bdProvider follow
set bdShortcut Space
set bdFollow "正在连接网页…"
set bdHint ""
set bdReco ""
set bdModel ""
set bdPort 11434
set bdMessage ""
set bdCounter 0
set bdBusy 0
set bdInfo "BioDesk"
proc bdOptions {} {
    if {$::bdProvider in {follow rules}} {
        grid remove .biodesk.model .biodesk.port
    } else {
        grid .biodesk.model
        if {$::bdProvider eq "local"} {grid .biodesk.port} else {grid remove .biodesk.port}
    }
}
proc bdSuggest {args} {
    global bdHint bdReco bdMessage bdShortcut bdMol
    set bdHint ""
    set bdReco ""
    set q [string tolower [string map {" " ""} [string trim $bdMessage]]]
    if {$bdShortcut eq "off" || [regexp {\s$} $bdMessage]} {return}
    set commands [list "查看共享数据" "查看 PyMOL 选区" "当前第几帧"]
    if {[lsearch -exact [molinfo list] $bdMol]>=0 && [molinfo $bdMol get numframes]>1} {
        set n [expr {min(4,[molinfo $bdMol get numframes])}]
        lappend commands "播放轨迹" "暂停轨迹" "跳到第 $n 帧"
    }
    foreach command $commands {
        set target [string tolower [string map {" " ""} $command]]
        if {$q eq "" || ([string first $q $target]==0 && $q ne $target)} {
            set bdReco $command
            set key [dict get {Space 空格 Tab Tab ArrowRight → CtrlSpace Ctrl+Space} $bdShortcut]
            set bdHint "${key}补全    $command"
            break
        }
    }
}
proc bdComplete {shortcut} {
    global bdMessage bdShortcut bdReco
    if {$shortcut ne $bdShortcut || $bdReco eq "" || [.biodesk.input selection present]} {return 0}
    if {[.biodesk.input index insert]!=[.biodesk.input index end]} {return 0}
    set bdMessage $bdReco
    .biodesk.input icursor end
    return 1
}
proc bdSend {} {
    global bdMessage bdCounter bdBusy bdModel bdProvider bdPort
    if {$bdBusy || [string trim $bdMessage] eq ""} {return}
    set bdBusy 1
    .biodesk.send configure -state disabled
    incr bdCounter
    set f [open question.tmp w]
    fconfigure $f -encoding utf-8 -translation lf
    puts $f "$bdCounter\n$bdProvider\n$bdModel\n$bdPort\n$bdMessage"
    close $f
    file rename -force question.tmp question.txt
    .biodesk.history insert end "你　$bdMessage\n"
    .biodesk.history see end
    set bdMessage ""
}
proc bdRefresh {} {
    global bdBusy bdCounter bdInfo bdMol bdShortcut bdProvider bdFollow
    if {![winfo exists .biodesk]} {return}
    if {[file exists settings.txt]} {
        set f [open settings.txt r]
        fconfigure $f -encoding utf-8
        set shortcut [gets $f]
        set bdFollow [gets $f]
        close $f
        if {$shortcut ne $bdShortcut} {
            set bdShortcut $shortcut
            bdSuggest
        }
    }
    if {[lsearch -exact [molinfo list] $bdMol]>=0} {
        set bdInfo "VMD   ·   第 [expr {1+[molinfo $bdMol get frame]}] / [molinfo $bdMol get numframes] 帧"
        if {$bdProvider eq "follow"} {append bdInfo "   ·   $bdFollow"}
    }
    if {$bdBusy && [file exists answer.txt]} {
        set f [open answer.txt r]
        fconfigure $f -encoding utf-8
        set seq [gets $f]
        set answer [read $f]
        close $f
        if {$seq eq $bdCounter} {
            .biodesk.history insert end "Agent　$answer\n\n"
            .biodesk.history see end
            set bdBusy 0
            .biodesk.send configure -state normal
        }
    }
    after 250 bdRefresh
}
proc bdShow {} {
    wm deiconify .biodesk
    raise .biodesk
    focus .biodesk.input
}
toplevel .biodesk
wm title .biodesk "VMD · BioDesk Agent"
wm geometry .biodesk 445x500+40+115
wm protocol .biodesk WM_DELETE_WINDOW {wm withdraw .biodesk}
if {[llength [info commands vmd_install_extension]]} {
    catch {vmd_install_extension biodesk bdShow {BioDesk Agent}}
}
grid columnconfigure .biodesk 0 -weight 1
grid rowconfigure .biodesk 1 -weight 1
ttk::label .biodesk.info -textvariable bdInfo -wraplength 408
text .biodesk.history -wrap char -width 35 -height 8 -padx 10 -pady 9 -bg "#1c2030" -fg "#e8ecff" -font {Helvetica 13}
.biodesk.history insert end "可以输入「跳到第 4 帧」「暂停轨迹」或「查看共享数据」。\n\n"
ttk::frame .biodesk.providers
foreach {value title} {follow 跟随网页 rules 本地规则 local 本地模型 cloud 云端API} {
    ttk::radiobutton .biodesk.providers.$value -text $title -variable bdProvider -value $value -command bdOptions
    pack .biodesk.providers.$value -side left
}
ttk::entry .biodesk.model -textvariable bdModel
ttk::entry .biodesk.port -textvariable bdPort
ttk::label .biodesk.note -text "模型 ID 可留空自动选择。云端可见问题及项目摘要。" -wraplength 360
ttk::entry .biodesk.input -textvariable bdMessage
ttk::label .biodesk.completion -textvariable bdHint
trace add variable bdMessage write bdSuggest
ttk::button .biodesk.send -text "发送给 VMD Agent" -command bdSend
ttk::button .biodesk.shared -text "查看共享数据" -command {set bdMessage "查看共享数据";bdSend}
set row 0
foreach item {info history providers model port note completion input send shared} {
    grid .biodesk.$item -column 0 -row $row -padx 12 -pady 4 -sticky nsew
    incr row
}
bind .biodesk.input <Return> bdSend
bind .biodesk.input <KeyPress-space> {if {!(%s & 0xfd) && [bdComplete Space]} {break}}
bind .biodesk.input <Escape> {set bdReco ""; set bdHint ""}
bind .biodesk.input <Tab> {if {[bdComplete Tab]} {break}}
bind .biodesk.input <Right> {if {[bdComplete ArrowRight]} {break}}
bind .biodesk.input <Control-space> {if {[bdComplete CtrlSpace]} {break}}
bind .biodesk.input <Shift-Tab> {focus [tk_focusPrev %W];break}
bdOptions
bdSuggest
bdRefresh
bdShow
