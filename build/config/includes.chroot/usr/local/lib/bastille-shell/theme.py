"""Bastille shell — flat theme.

Designed to be cheap on software-rendered, low-memory machines: every surface is opaque (no alpha
blending over the desktop), there are no blurs, box-shadows, transitions or animations, and borders
are a single hairline. It uses the same tokens as the Bastille apps:
  s0 #0b0b0b · s1 #151515 · s2 #1a1a19 · s3 #1e1e1d · border rgba(255,255,255,.10)
  text #f0efec / #c3c2b7 / #898781 · accent #2a78d6
"""

CSS = """
window.shell, window.shell.background { background: none; background-color: transparent; }
window.shell.catcher { background: transparent; }
label { color: #f0efec; }
.dim { color: #898781; }
.small { font-size: 11px; }
.title { font-weight: 600; font-size: 14px; }
.big { font-size: 28px; font-weight: 300; }
.mono { font-family: monospace; }

/* top bar */
.bar { background: #0b0b0b; border-bottom: 1px solid rgba(255,255,255,0.08); min-height: 28px; padding: 0 8px; }
.bar label { font-size: 12px; font-weight: 500; color: #e6e5e0; }
.bar .app { font-weight: 700; color: #f0efec; }
.barbtn { background: transparent; background-image: none; border: none; box-shadow: none;
          border-radius: 6px; padding: 0 8px; min-height: 22px; color: #e6e5e0; }
.barbtn:hover, .barbtn.active { background: #1e1e1d; }
.barbtn:active { background: #262625; }
.barbtn.dim label { color: #a8a7a0; font-weight: 400; }
.sysgroup { background: #151515; border: 1px solid rgba(255,255,255,0.08); border-radius: 8px;
            padding: 0 2px; margin: 3px 4px; }
.sysgroup .barbtn { padding: 0 7px; border-radius: 6px; min-height: 20px; }
.sysgroup .barbtn:hover { background: #1e1e1d; }
.sysgroup .sep-v { min-width: 1px; background: rgba(255,255,255,0.10); margin: 5px 1px; }
.clockbtn label { font-weight: 600; font-size: 12px; }

/* dock */
.dock { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 22px; padding: 6px 10px; }
.sq { background: #1c1d20; border: 1px solid rgba(255,255,255,0.12); border-radius: 23%; }
.dockbtn { background: transparent; background-image: none; border: none; box-shadow: none;
           border-radius: 14px; padding: 4px; min-width: 0; min-height: 0; }
.dockbtn:hover { background: #1e1e1d; }
.dockbtn:active { background: #262625; }
.dot { min-width: 4px; min-height: 4px; border-radius: 2px; background: #f0efec; }
.dock-sep { min-width: 1px; background: rgba(255,255,255,0.14); margin: 8px 6px; }

/* menus */
.menu { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; padding: 5px; }
.menuitem { background: transparent; background-image: none; border: none; box-shadow: none;
            border-radius: 6px; padding: 4px 12px; min-height: 24px; }
.menuitem:hover { background: #2a78d6; }
.menuitem label { font-size: 13px; }
.menuitem .hint { color: #898781; font-size: 12px; }
.menusep { min-height: 1px; background: rgba(255,255,255,0.10); margin: 5px 8px; }
.submenu { padding: 2px 0 2px 12px; }

/* dialogs */
.dialog { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 14px; padding: 20px; }
.fqrow { background: transparent; background-image: none; border: none; box-shadow: none; border-radius: 8px;
         padding: 6px 10px; }
.fqrow:hover { background: #1e1e1d; }
.fqrow.sel { background: #2a78d6; }
.kv label.dim { font-size: 12px; }

/* launcher: command palette */
.lp { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 14px; }
.lp-head { padding: 0 18px; min-height: 58px; border-bottom: 1px solid rgba(255,255,255,0.08); }
.lp-head entry, .lp-head entry text { background: transparent; color: #f0efec; font-size: 17px; border: none;
                                      box-shadow: none; outline: none; min-height: 0; }
.lp-head entry placeholder, .lp-head entry text placeholder { color: #898781; }
.lp-kbd { font-size: 10px; font-weight: 600; color: #898781; background: #1a1a19;
          border: 1px solid rgba(255,255,255,0.10); border-radius: 5px; padding: 1px 6px; }
.lp-tabs { padding: 8px 12px; border-bottom: 1px solid rgba(255,255,255,0.08); }
.lp-tab { padding: 4px 10px; border-radius: 6px; background: transparent; background-image: none; border: none;
          box-shadow: none; min-height: 0; }
.lp-tab label { font-size: 12px; font-weight: 500; color: #898781; }
.lp-tab:hover { background: #1a1a19; }
.lp-tab:hover label { color: #f0efec; }
.lp-tab.on { background: #14233a; }
.lp-tab.on label { color: #7ab8f5; }
.lp-results { padding: 4px 8px 8px 8px; }
.lp-sec { font-size: 10px; font-weight: 600; letter-spacing: 0.06em; color: #898781; padding: 10px 10px 4px 10px; }
.lp-row { background: transparent; background-image: none; border: none; box-shadow: none; border-radius: 8px;
          padding: 7px 10px; min-height: 0; }
.lp-row:hover { background: #1a1a19; }
.lp-row.sel { background: #14233a; box-shadow: inset 2px 0 0 #2a78d6; }
.lp-title { font-size: 13px; font-weight: 500; color: #f0efec; }
.lp-sub { font-size: 11px; color: #898781; }
.lp-tag { font-size: 9px; font-weight: 700; color: #898781; background: #1a1a19;
          border: 1px solid rgba(255,255,255,0.10); border-radius: 4px; padding: 1px 6px; }
.lp-row.sel .lp-tag { color: #7ab8f5; background: #14233a; border-color: #1f3b66; }
.lp-foot { padding: 8px 16px; border-top: 1px solid rgba(255,255,255,0.08); }
.lp-foot label { font-size: 11px; color: #898781; }
.lp-empty { font-size: 13px; color: #898781; padding: 26px 0; }
.lp-tile { background: transparent; background-image: none; border: none; box-shadow: none; border-radius: 10px;
           padding: 10px 4px; min-height: 0; }
.lp-tile:hover { background: #1a1a19; }
.lp-tile.sel { background: #14233a; box-shadow: inset 0 0 0 1px #1f3b66; }
.lp-tile label { font-size: 11px; color: #c3c2b7; }
.gridbtn { background: transparent; background-image: none; border: none; box-shadow: none;
           border-radius: 12px; padding: 8px; }
.gridbtn:hover { background: #1a1a19; }

/* notification centre + widgets */
.nc { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 16px; padding: 14px; }
.ncard { background: #1a1a19; border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 10px 12px; }
.sechead { font-weight: 600; font-size: 14px; }
.eyebrow { font-size: 10px; font-weight: 600; letter-spacing: 0.06em; color: #898781; }
.pill { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px;
        padding: 4px 12px; background-image: none; box-shadow: none; min-height: 0; font-size: 12px; }
.pill label { font-size: 12px; font-weight: 500; }
.pill:hover { background: #222221; }
.pill.pri { background: #2a78d6; border-color: #2a78d6; }
.pill.pri label { color: #fff; font-weight: 600; }
.pill.pri:hover { background: #3385e3; }
.pill.danger { background: #d03b3b; border-color: #d03b3b; }
.pill.danger label { color: #fff; font-weight: 600; }
.pill.danger:hover { background: #e24d4d; }
.widget { background: #1a1a19; border: 1px solid rgba(255,255,255,0.08); border-radius: 14px; padding: 12px; }
.widget.accent { background: #14233a; border-color: #1f3b66; }
.widget.green { background: #0f2415; border-color: #1b4125; }
.widget.amber { background: #2a2108; border-color: #4a3a0e; }
.widget.violet { background: #1b1430; border-color: #33275a; }
.wtitle { font-size: 10px; font-weight: 600; letter-spacing: 0.06em; color: #898781; }
.wbig { font-size: 30px; font-weight: 300; color: #f0efec; }
.wmid { font-size: 18px; font-weight: 500; color: #f0efec; }
.wsub { font-size: 12px; color: #898781; }
.wrow { font-size: 12px; color: #c3c2b7; }
.evbar { min-width: 3px; min-height: 28px; border-radius: 2px; background: #2fb457; }
.wchk { min-width: 16px; min-height: 16px; border-radius: 8px; border: 1.5px solid #898781; background: transparent;
        background-image: none; box-shadow: none; padding: 0; }
.wchk.on { background: #2a78d6; border-color: #2a78d6; }
.wbtn { background: #222221; border: none; border-radius: 8px; min-height: 0; padding: 3px 10px; box-shadow: none;
        background-image: none; font-size: 11px; }
.wbtn:hover { background: #2a2a29; }
.wbtn.pri { background: #2a78d6; }
.wbtn.pri label { color: #fff; }
.wbar trough { min-height: 5px; background: #262625; border-radius: 3px; }
.wbar progress { min-height: 5px; background: #2a78d6; border-radius: 3px; }
.wbar.green progress { background: #3fb950; }
.wbar.amber progress { background: #fab219; }
.wbar.red progress { background: #f47070; }
.calday { font-size: 11px; color: #c3c2b7; min-width: 28px; min-height: 22px; border-radius: 11px; }
.calday.dow { color: #898781; font-size: 10px; font-weight: 600; }
.calday.off { color: #4a4a48; }
.calday.today { background: #2a78d6; color: #fff; font-weight: 700; }
.gallery { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 16px; }
.sidebtn { background: transparent; background-image: none; border: none; box-shadow: none;
           border-radius: 8px; padding: 7px 12px; min-height: 0; }
.sidebtn:hover { background: #1a1a19; }
.sidebtn.sel { background: #14233a; }
.sidebtn.sel label { color: #7ab8f5; }
.search { background: #1a1a19; border: 1px solid rgba(255,255,255,0.10); border-radius: 8px;
          padding: 0 8px; min-height: 32px; }
.search:focus-within { border-color: #2a78d6; }
.search text, .search { color: #f0efec; }
.badge { min-width: 20px; min-height: 20px; border-radius: 10px; padding: 0; background-image: none;
         box-shadow: none; border: 2px solid #151515; }
.badge.minus { background: #e5483f; }
.badge.plus { background: #2fb457; }
.badge.mv { background: #3a3a39; }
.addtile { background: #1a1a19; border: 1px dashed rgba(255,255,255,0.25); border-radius: 14px;
           background-image: none; box-shadow: none; min-height: 52px; }
.addtile:hover { background: #222221; }

/* control centre */
.cc { background: #151515; border: 1px solid rgba(255,255,255,0.12); border-radius: 16px; padding: 12px; }
.tile { background: #1a1a19; border: 1px solid rgba(255,255,255,0.08); border-radius: 14px; padding: 8px 10px; }
.tilecircle { min-width: 36px; min-height: 36px; border-radius: 18px; padding: 0; background-image: none;
              background: #262625; border: none; box-shadow: none; }
.tilecircle:hover { background: #2e2e2d; }
.tile.on .tilecircle { background: #2a78d6; }
.tile.on .tilecircle:hover { background: #3385e3; }
.tilebody { background: transparent; background-image: none; border: none; box-shadow: none; padding: 2px 4px;
            border-radius: 10px; }
.tilebody:hover { background: #222221; }
.slidebox { background: #1a1a19; border: 1px solid rgba(255,255,255,0.08); border-radius: 14px; padding: 10px 14px; }
.netrow { background: transparent; background-image: none; border: none; box-shadow: none; border-radius: 10px;
          padding: 6px 8px; }
.netrow:hover { background: #1e1e1d; }
.netcircle { min-width: 30px; min-height: 30px; border-radius: 15px; background: #262625; }
.netcircle.on { background: #2a78d6; }
.group { background: #1a1a19; border: 1px solid rgba(255,255,255,0.08); border-radius: 14px; padding: 4px; }
.sep { min-height: 1px; background: rgba(255,255,255,0.08); margin: 0 10px; }
.cc entry, .nc entry { background: #1a1a19; border: 1px solid rgba(255,255,255,0.12); border-radius: 8px;
                       color: #f0efec; min-height: 30px; padding: 0 8px; box-shadow: none; }
switch { background: #2a2a29; border: none; border-radius: 14px; min-width: 40px; min-height: 22px;
         outline: none; box-shadow: none; }
switch:checked { background: #2a78d6; }
switch slider { background: #ffffff; border-radius: 10px; min-width: 18px; min-height: 18px; margin: 2px;
                border: none; box-shadow: none; }
.toast { background: #151515; border: 1px solid rgba(255,255,255,0.14); border-radius: 14px; padding: 12px 14px; }
scale { outline: none; padding: 0; }
scale trough { background: #2a2a29; border: none; border-radius: 3px; min-height: 6px; outline: none; }
scale highlight { background: #2a78d6; border-radius: 3px; }
scale slider { min-width: 14px; min-height: 14px; margin: -4px 0; background: #ffffff; border: none;
               border-radius: 7px; box-shadow: none; outline: none; }
textview, textview text { background: transparent; color: #f0efec; }
.nc textview { background: #151515; border-radius: 8px; }
calendar { background: transparent; color: #f0efec; border: none; }
calendar:selected { background: #2a78d6; border-radius: 12px; }
"""
