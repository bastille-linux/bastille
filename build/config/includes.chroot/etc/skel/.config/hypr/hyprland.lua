-- Bastille Hyprland rice. WM changes take effect after logging out and back in.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })

hl.config({
    general = {
        gaps_in = 8,
        gaps_out = 6,
        border_size = 1,
        col = {
            active_border = "rgba(4f8fd4ff)",
            inactive_border = "rgba(1f3a5fff)",
        },
        layout = "dwindle",
    },
    decoration = { rounding = 10 },
})

hl.on("hyprland.start", function()
    hl.exec_cmd("bastille-shell")
    hl.exec_cmd("bastille-launch-services")
    hl.exec_cmd("bastille-autostart")
end)

local mod = "SUPER"
hl.bind(mod .. " + RETURN", hl.dsp.exec_cmd("bastille-open-terminal"))
hl.bind(mod .. " + SPACE", hl.dsp.exec_cmd("bastille-shell --launcher search"))
hl.bind(mod .. " + C", hl.dsp.exec_cmd("bastille-shell --control"))
hl.bind(mod .. " + Q", hl.dsp.window.close())
hl.bind(mod .. " + ESCAPE", hl.dsp.exec_cmd("/usr/local/sbin/bastille-lock"))
hl.bind(mod .. " + SHIFT + E", hl.dsp.exec_cmd("bastille-powermenu"))
for i = 1, 5 do
    hl.bind(mod .. " + " .. i, hl.dsp.focus({ workspace = i }))
    hl.bind(mod .. " + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
end
