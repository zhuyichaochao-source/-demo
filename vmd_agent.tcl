# A native VMD/Tk window. The mailbox is private to this display.
# Set the initial representation once. Switching frames or focusing the window
# leaves the user's camera and any additional representations untouched.
proc bdProtein {} {
    set ca [atomselect $::bdMol "protein and name CA"]
    set n [$ca num]
    $ca delete
    return [expr {$n>=4}]
}
proc bdView {style} {
    global bdMol bdBase bdAccent bdHighlight
    if {[lsearch -exact [molinfo list] $bdMol]<0} {return}
    set main [mol repindex $bdMol $bdBase]
    if {$main<0} {return}
    set detail [mol repindex $bdMol $bdAccent]
    if {$detail>=0} {mol showrep $bdMol $detail off}
    mol modselect $main $bdMol all
    mol modcolor $main $bdMol Name
    if {$style eq "cartoon" && [bdProtein]} {
        mol modselect $main $bdMol protein
        mol modstyle $main $bdMol NewCartoon 0.36 22.0 4.3 0
        mol modcolor $main $bdMol Index
        if {$detail>=0} {mol showrep $bdMol $detail on}
    } elseif {$style eq "surface"} {
        mol modstyle $main $bdMol VDW 0.88 20.0
    } elseif {$style eq "lines"} {
        mol modstyle $main $bdMol Lines 2.0
    } else {
        mol modstyle $main $bdMol CPK 0.85 0.23 20.0 18.0
    }
    display update
}
proc bdFit {} {
    display resetview
    if {[bdProtein]} {
        scale by 1.62
    } else {
        scale by 1.28
    }
    display update
}
proc bdInitScene {} {
    global bdMol bdBase bdAccent bdHighlight
    set bdBase [mol repname $bdMol 0]
    axes location Off
    display projection Orthographic
    display depthcue off
    catch {display antialias on}
    color change rgb 32 0.062 0.074 0.119
    color Display Background 32
    color scale method BWR
    catch {color scale colors BWR {0.04 0.88 0.77} {0.42 0.63 1.00} {1.00 0.47 0.72}}
    color Name C silver
    mol addrep $bdMol
    set i [expr {[molinfo $bdMol get numreps]-1}]
    set bdAccent [mol repname $bdMol $i]
    mol modselect $i $bdMol "not (protein or water)"
    mol modstyle $i $bdMol CPK 0.78 0.20 16 14
    mol modcolor $i $bdMol Name
    mol addrep $bdMol
    incr i
    set bdHighlight [mol repname $bdMol $i]
    mol modselect $i $bdMol none
    mol modstyle $i $bdMol CPK 1.18 0.22 20 18
    mol modcolor $i $bdMol ColorID 9
    if {[catch {bdView cartoon}]} {bdView sticks}
    bdFit
}
if {[catch {bdInitScene} bdViewError]} {
    catch {mol modstyle 0 $bdMol CPK 0.85 0.23 18 16}
    catch {display resetview}
    set f [open scene-error.txt w]
    puts $f $bdViewError
    close $f
}

package require Tk
encoding system utf-8
source -encoding utf-8 simulation.tcl
set bdLabel "BioDesk"
set bdTint "#74e5cd"
if {[file exists badge.txt]} {
    set f [open badge.txt r]
    fconfigure $f -encoding utf-8
    set bdLabel [gets $f]
    set bdTint [gets $f]
    close $f
    mol rename $bdMol $bdLabel
}
set bdPeer 0
set bdRequestSeq 0
set bdLocatePending 0
set bdLinkStatus ""
set bdPickCount 0
set bdHighlightRev 0
proc bdSelectIndices {indices} {
    global bdMol bdHighlight
    set rep [mol repindex $bdMol $bdHighlight]
    if {$rep<0} {return}
    if {[llength $indices]} {
        mol modselect $rep $bdMol "index [join $indices { }]"
    } else {
        mol modselect $rep $bdMol none
    }
    display update
}
proc bdPicked {args} {
    if {![info exists ::vmd_pick_mol] || $::vmd_pick_mol!=$::bdMol || ![info exists ::vmd_pick_atom]} {return}
    set id $::vmd_pick_atom
    if {![string is integer -strict $id] || $id<0 || $id>=[molinfo $::bdMol get numatoms]} {return}
    incr ::bdPickCount
    set f [open picked.tmp w]
    puts $f "$::bdPickCount $id"
    close $f
    file rename -force picked.tmp picked.txt
    after idle [list catch [list bdSelectIndices [list $id]]]
}
trace add variable ::vmd_pick_atom write bdPicked
proc bdPeers {} {
    global bdPeer bdRequestSeq bdLocatePending bdLinkStatus bdHighlightRev
    if {[file exists detached]} {
        set bdLinkStatus "已断开连接"
        .biodesk.sync configure -state disabled
        .biodesk.links.web configure -state disabled
        .biodesk.links.mol configure -state disabled
        .biodesk.links.mark configure -bg "#949aa8"
        return
    }
    if {[file exists sync.txt]} {
        set f [open sync.txt r]
        fconfigure $f -encoding utf-8
        set state [gets $f]
        close $f
        .biodesk.sync configure -text "$state · 设置同步"
    }
    if {[file exists peers.txt]} {
        set f [open peers.txt r]
        set line [gets $f]
        close $f
        if {[scan $line "%d %d" peer self]==2 && $bdPeer!=$peer} {
            set bdPeer $peer
            .biodesk.links.mol configure -text [expr {$peer ? "定位 PyMOL" : "打开 PyMOL"}]
        }
    }
    if {[file exists highlight.txt]} {
        set f [open highlight.txt r]
        set ids [split [gets $f]]
        close $f
        if {[lindex $ids 0]>$bdHighlightRev} {
            set bdHighlightRev [lindex $ids 0]
            bdSelectIndices [lrange $ids 1 end]
        }
    }
    if {$bdLocatePending && [file exists located.txt]} {
        set f [open located.txt r]
        fconfigure $f -encoding utf-8
        set seq [gets $f]
        set line [gets $f]
        close $f
        if {$seq eq $bdRequestSeq} {
            set bdLinkStatus $line
            set bdLocatePending 0
            .biodesk.links.web configure -state normal
            .biodesk.links.mol configure -state normal
        }
    }
}
proc bdLocate {target} {
    global bdRequestSeq bdLocatePending bdLinkStatus
    if {$bdLocatePending} {return}
    incr bdRequestSeq
    set bdLocatePending 1
    set bdLinkStatus "正在定位…"
    .biodesk.links.web configure -state disabled
    .biodesk.links.mol configure -state disabled
    set f [open locate.tmp w]
    puts $f "$bdRequestSeq $target"
    close $f
    file rename -force locate.tmp locate.txt
}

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
set bdSuggestKey ""
set bdRank {}
set bdRequest 0
set bdWaiting ""
set bdDismissed 0
set bdRequestTitle "用模型推荐"
proc bdOptions {} {
    if {$::bdProvider in {follow rules}} {
        grid remove .biodesk.model .biodesk.port
    } else {
        grid .biodesk.model
        if {$::bdProvider eq "local"} {grid .biodesk.port} else {grid remove .biodesk.port}
    }
}
# Suggestions contain only local labels. The model can reorder known IDs.
proc bdContext {} {
    global bdMol bdPlay bdProvider bdModel bdPort bdFollow
    if {[lsearch -exact [molinfo list] $bdMol]<0} {return {}}
    set total [molinfo $bdMol get numframes]
    set n [expr {$bdPlay ? 0 : 1+[molinfo $bdMol get frame]}]
    set config [expr {$bdProvider eq "follow" ? $bdFollow : [list $bdModel $bdPort]}]
    return [list $total $n $bdPlay $bdProvider $config]
}
proc bdCommands {} {
    set choices [dict create]
    set state [bdContext]
    if {![llength $state]} {return $choices}
    lassign $state total n play
    if {$total>1} {
        if {$play} {
            dict set choices pause "暂停轨迹"
        } else {
            dict set choices play "播放轨迹"
            if {$n<$total} {dict set choices next "跳到第 [expr {$n+1}] 帧"}
            if {$n>1} {dict set choices previous "跳到第 [expr {$n-1}] 帧"}
        }
        dict set choices current "当前第几帧"
    }
    dict set choices shared "查看共享数据"
    dict set choices otherSelection "查看 PyMOL 选区"
    dict set choices current "当前第几帧"
    return $choices
}
proc bdSuggest {args} {
    global bdHint bdReco bdMessage bdShortcut bdRank bdSuggestKey bdDismissed bdRequestTitle
    if {[llength $args]} {set bdDismissed 0}
    set key [bdContext]
    if {$key ne $bdSuggestKey} {
        set bdSuggestKey $key
        set bdRank {}
        set bdRequestTitle "用模型推荐"
        set bdDismissed 0
    }
    set bdHint ""
    set bdReco ""
    set q [string tolower [string map {" " ""} [string trim $bdMessage]]]
    if {$bdDismissed || $bdShortcut eq "off" || [regexp {\s$} $bdMessage]} {return}
    set commands [bdCommands]
    foreach id [concat $bdRank [dict keys $commands]] {
        if {![dict exists $commands $id]} {continue}
        set command [dict get $commands $id]
        set target [string tolower [string map {" " ""} $command]]
        if {$q eq "" || ([string first $q $target]==0 && $q ne $target)} {
            set bdReco $command
            set key [dict get {Space 空格 Tab Tab ArrowRight → CtrlSpace Ctrl+Space} $bdShortcut]
            set bdHint "${key}补全    $command"
            break
        }
    }
}
proc bdRankRequest {} {
    global bdRequest bdWaiting bdRequestTitle bdProvider bdModel bdPort bdShortcut bdDismissed
    if {$bdWaiting ne "" || $bdShortcut eq "off"} {return}
    set state [bdContext]
    if {![llength $state]} {return}
    set bdDismissed 0
    incr bdRequest
    set bdWaiting $state
    set bdRequestTitle "推荐中…"
    .biodesk.recommend configure -state disabled
    set f [open rank.tmp w]
    fconfigure $f -encoding utf-8 -translation lf
    puts $f "$bdRequest\n$bdProvider\n$bdModel\n$bdPort\n[dict keys [bdCommands]]"
    close $f
    file rename -force rank.tmp rank.txt
}
proc bdRankResult {} {
    global bdRequest bdWaiting bdRequestTitle bdRank
    if {$bdWaiting eq "" || ![file exists ranked.txt]} {return}
    set f [open ranked.txt r]
    set seq [gets $f]
    set ids [gets $f]
    close $f
    if {$seq ne $bdRequest} {return}
    if {$bdWaiting eq [bdContext]} {
        set bdRank {}
        set commands [bdCommands]
        foreach id [split $ids] {
            if {[dict exists $commands $id]} {lappend bdRank $id}
        }
        set bdRequestTitle [expr {[llength $bdRank] ? "模型已排序 · 再次推荐" : "即时推荐 · 重试模型"}]
        bdSuggest
    }
    set bdWaiting ""
    focus .biodesk.input
}
proc bdComplete {shortcut} {
    global bdMessage bdShortcut bdReco
    if {$shortcut ne $bdShortcut || $bdReco eq "" || [.biodesk.input selection present]} {return 0}
    if {[.biodesk.input index insert]!=[.biodesk.input index end]} {return 0}
    set previous $bdReco
    bdSuggest
    if {$bdReco eq "" || $bdReco ne $previous} {return 0}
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
    catch {bdPeers}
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
    if {$::bdLinkStatus ne ""} {append bdInfo "   ·   $::bdLinkStatus"}
    if {[bdContext] ne $::bdSuggestKey} {bdSuggest}
    bdRankResult
    set blocked [expr {$bdShortcut eq "off" || $::bdWaiting ne "" || $bdProvider eq "rules" ||
                  ($bdProvider eq "follow" && ![regexp {^(本地模型|云端 API) .+} $bdFollow])}]
    .biodesk.recommend configure -state [expr {$blocked ? "disabled" : "normal"}]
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
wm title .biodesk "VMD · $bdLabel · BioDesk Agent"
wm geometry .biodesk 490x660+32+72
wm protocol .biodesk WM_DELETE_WINDOW {wm withdraw .biodesk}
if {[llength [info commands vmd_install_extension]]} {
    catch {vmd_install_extension biodesk bdShow {BioDesk Agent}}
}
grid columnconfigure .biodesk 0 -weight 1
grid rowconfigure .biodesk 2 -weight 1
ttk::frame .biodesk.links
label .biodesk.links.mark -text $bdLabel -bg $bdTint -fg "#111726" -padx 8 -pady 5 -font {Helvetica 12 bold}
ttk::button .biodesk.links.web -text "定位网页" -command {bdLocate web}
ttk::button .biodesk.links.mol -text "打开 PyMOL" -command {bdLocate pymol}
pack .biodesk.links.mark -side left -padx 3
pack .biodesk.links.mol .biodesk.links.web -side right -padx 2
ttk::label .biodesk.info -textvariable bdInfo -wraplength 408
text .biodesk.history -wrap char -width 35 -height 8 -padx 10 -pady 9 -bg "#1c2030" -fg "#e8ecff" -font {Helvetica 13}
.biodesk.history insert end "同色标记表示同一项目。默认各自独立，可点「设置同步」。空格补全，回车发送。模型推荐只发送帧状态和候选指令。\n\n"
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
ttk::button .biodesk.recommend -textvariable bdRequestTitle -command bdRankRequest
ttk::frame .biodesk.views
foreach {name label} {cartoon 丝带 sticks 球棍 surface 球体 lines 线框 fit 居中} {
    set action [list bdView $name]
    if {$name eq "fit"} {set action bdFit}
    ttk::button .biodesk.views.$name -text $label -width 5 -command $action
    pack .biodesk.views.$name -side left -fill x -expand true
}
ttk::button .biodesk.sync -text "独立视图 · 设置同步" -command {bdLocate settings}
ttk::button .biodesk.md -text "运行模拟…" -command ::bdmd::show
ttk::frame .biodesk.pick
ttk::button .biodesk.pick.select -text "点选原子" -command {mouse mode pick}
ttk::button .biodesk.pick.rotate -text "旋转视角" -command {mouse mode 0}
ttk::label .biodesk.pick.note -text "用 P 点选，R 返回旋转"
pack .biodesk.pick.select .biodesk.pick.rotate .biodesk.pick.note -side left -padx 3
set row 0
foreach item {links info history md sync views pick providers model port note completion input send recommend shared} {
    grid .biodesk.$item -column 0 -row $row -padx 12 -pady 4 -sticky nsew
    incr row
}
bind .biodesk.input <Return> bdSend
bind .biodesk.input <KeyPress-space> {if {!(%s & 0xfd) && [bdComplete Space]} {break}}
bind .biodesk.input <Escape> {set bdDismissed 1; set bdReco ""; set bdHint ""}
bind .biodesk.input <Tab> {if {[bdComplete Tab]} {break}}
bind .biodesk.input <Right> {if {[bdComplete ArrowRight]} {break}}
bind .biodesk.input <Control-space> {if {[bdComplete CtrlSpace]} {break}}
bind .biodesk.input <Shift-Tab> {focus [tk_focusPrev %W];break}
bdOptions
bdSuggest
bdRefresh
bdShow
