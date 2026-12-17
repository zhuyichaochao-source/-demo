# VMD submits only the files chosen by the user. No uploaded script is sourced.
namespace eval ::bdmd {
    variable root [pwd]
    variable engine NAMD
    variable seq 0
    variable state idle
    variable title "选择同一套输入文件，先检查再运行。"
    variable details "计算在本机运行，任务和网页共享。"
    variable names ""
    variable hint ""
    variable progress 0
    variable previous ""
    variable waiting 0
    variable started 0
    variable stage ""
    variable formats
    array set formats {
        NAMD {PSF + PDB + PRM，可加 .namd 或 .conf}
        OpenMM {System XML + PDB，可加参数 JSON}
        CHARMM {PSF + PDB / CRD + PRM，可加 RTF 和 .inp}
        GROMACS {单个 TPR，或 MDP + TOP + GRO / PDB 及 ITP}
    }
}
proc ::bdmd::refresh {} {
    variable state
    variable engine
    variable hint
    variable formats
    variable waiting
    if {![winfo exists .bdmd]} {return}
    set hint $formats($engine)
    set busy [expr {$waiting || $state in {running queued cancelling opening}}]
    .bdmd.engine configure -state [expr {$busy ? "disabled" : "readonly"}]
    .bdmd.pick configure -state [expr {$busy ? "disabled" : "normal"}]
    .bdmd.buttons.start configure -text "运行 $engine" -state [expr {!$busy && $state eq "ready" ? "normal" : "disabled"}]
    .bdmd.buttons.stop configure -state [expr {!$waiting && $state in {running queued} ? "normal" : "disabled"}]
    .bdmd.buttons.load configure -state [expr {!$busy && $state eq "succeeded" ? "normal" : "disabled"}]
}
proc ::bdmd::reset {} {
    variable state idle
    variable title "请选择输入文件"
    variable details "一次多选一套输入文件，合计上限为 24 MB。"
    variable progress 0
    variable names ""
    refresh
}
proc ::bdmd::request {op {files {}}} {
    variable root
    variable seq
    variable engine
    variable waiting
    variable started
    variable title
    variable previous
    if {$waiting} {return}
    incr seq
    set tmp [file join $root md-request.tmp]
    set f [::open $tmp w]
    fconfigure $f -encoding utf-8 -translation lf
    puts $f "$seq\n$op\n$engine"
    foreach name $files {puts $f $name}
    close $f
    file rename -force $tmp [file join $root md-request.txt]
    set waiting 1
    set previous ""
    set started [clock seconds]
    set title "正在处理…"
    refresh
}
proc ::bdmd::cleanup {} {
    variable stage
    if {$stage eq ""} {return}
    for {set i 0} {$i<40} {incr i} {
        catch {file delete [file join $stage $i.bin]}
    }
    catch {file delete $stage}
    set stage ""
}
proc ::bdmd::selectFiles {paths} {
    variable root
    variable stage
    variable names
    variable seq
    variable state
    variable title
    variable waiting
    if {$waiting || $state in {running queued cancelling opening} || ![llength $paths]} {return}
    reset
    set filenames {}
    set total 0
    if {[catch {
        if {[llength $paths]>40} {error "输入文件不能超过 40 个。"}
        foreach src $paths {
            set name [file tail $src]
            if {[regexp {[\r\n]} $name] || [file type $src] ne "file"} {error "请选择普通数据文件。"}
            incr total [file size $src]
            if {$total>24000000} {error "输入文件合计不能超过 24 MB。"}
            lappend filenames $name
        }
        set stage [file join $root md-input-[expr {$seq+1}]]
        file mkdir $stage
        set i 0
        foreach src $paths {
            file copy -- $src [file join $stage $i.bin]
            incr i
        }
        set names [join $filenames " · "]
        if {[string length $names]>140} {set names "[string range $names 0 135]…"}
        request inspect $filenames
    } reason]} {
        cleanup
        set state error
        set title "无法导入文件。$reason"
        refresh
    }
}
proc ::bdmd::choose {} {
    set prev [pwd]
    set paths [tk_getOpenFile -parent .bdmd -multiple 1 -title "选择本次模拟用到的所有输入文件"]
    cd $prev
    selectFiles $paths
}
proc ::bdmd::poll {} {
    variable root
    variable seq
    variable state
    variable waiting
    variable previous
    variable progress
    variable title
    variable details
    variable started
    if {![winfo exists .bdmd]} {return}
    after 300 ::bdmd::poll
    if {!$waiting && $state ni {queued running cancelling opening}} {return}
    if {$waiting && [clock seconds]-$started>40} {
        set waiting 0
        set state error
        set title "连接超时，请在网页核对任务状态。"
        set details "若服务已重启，请从网页重新打开 VMD。"
        cleanup
        refresh
        return
    }
    set p [file join $root md-status.txt]
    if {![file isfile $p]} {return}
    set f [::open $p r]
    fconfigure $f -encoding utf-8
    set msg [read $f]
    close $f
    if {$msg eq $previous} {return}
    set lines [split $msg "\n"]
    if {[lindex $lines 0] ne $seq || ![string is integer -strict [lindex $lines 2]]} {return}
    set previous $msg
    set state [lindex $lines 1]
    set progress [lindex $lines 2]
    set title [lindex $lines 3]
    set details [lindex $lines 4]
    set waiting 0
    cleanup
    refresh
}
proc ::bdmd::show {} {
    if {[winfo exists .bdmd]} {
        wm deiconify .bdmd
        raise .bdmd
        return
    }
    toplevel .bdmd
    wm title .bdmd "BioDesk · 运行模拟"
    wm protocol .bdmd WM_DELETE_WINDOW {wm withdraw .bdmd}
    wm minsize .bdmd 450 350
    ttk::label .bdmd.header -text "本机模拟" -font {Helvetica 15 bold}
    ttk::combobox .bdmd.engine -values {NAMD GROMACS OpenMM CHARMM} -textvariable ::bdmd::engine -state readonly
    bind .bdmd.engine <<ComboboxSelected>> ::bdmd::reset
    ttk::label .bdmd.hint -textvariable ::bdmd::hint -wraplength 424
    ttk::button .bdmd.pick -text "选择输入文件…" -command ::bdmd::choose
    ttk::label .bdmd.files -textvariable ::bdmd::names -wraplength 424
    ttk::label .bdmd.status -textvariable ::bdmd::title -wraplength 424
    ttk::progressbar .bdmd.progress -variable ::bdmd::progress -maximum 100 -mode determinate
    ttk::label .bdmd.details -textvariable ::bdmd::details -wraplength 424
    ttk::frame .bdmd.buttons
    ttk::button .bdmd.buttons.start -command {::bdmd::request start}
    ttk::button .bdmd.buttons.stop -text "停止" -command {::bdmd::request cancel}
    ttk::button .bdmd.buttons.load -text "打开轨迹" -command {::bdmd::request open}
    pack .bdmd.buttons.start .bdmd.buttons.stop .bdmd.buttons.load -side left -fill x -expand true -padx 2
    foreach name {header engine hint pick files status progress details buttons} {
        pack .bdmd.$name -side top -padx 16 -pady 6 -fill x
    }
    reset
    poll
}
