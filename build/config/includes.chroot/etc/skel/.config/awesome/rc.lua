-- Bastille OS — awesome: the stock config plus Bastille's keys.
dofile("/etc/xdg/awesome/rc.lua")
local awful = require("awful")
local gears = require("gears")
local mod = "Mod4"
root.keys(gears.table.join(root.keys(),
  awful.key({ mod }, "Return", function() awful.spawn("bastille-open-terminal") end),
  awful.key({ mod }, "space",  function() awful.spawn("bastille-shell --launcher search") end),
  awful.key({ mod }, "c",      function() awful.spawn("bastille-shell --control") end),
  awful.key({ mod }, "comma",  function() awful.spawn("bastille-settings") end),
  awful.key({ mod }, "Escape", function() awful.spawn("/usr/local/sbin/bastille-lock") end)
))
