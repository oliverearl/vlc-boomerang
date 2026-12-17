-- A VLC Lua interface can drive the extension headlessly. The GUI normally
-- dispatches input changes and the deactivation request for us.
local function wait(ms)
    vlc.misc.mwait(vlc.misc.mdate() + ms * 1000)
end

local function await(predicate)
    for i = 1, 100 do
        if predicate() then return end
        wait(50)
    end
    error("Timed out waiting for VLC")
end

local function start()
    activate()
    await(function()
        local item = vlc.input.item()
        return item and item:uri():match("^http://127%.0%.0%.1:")
    end)
    input_changed()
end

local function check_error(flag, expected)
    local marker = os.getenv("HOME") .. "/" .. flag
    assert(io.open(marker, "w")):close()
    local message
    local original_dialog = vlc.dialog
    vlc.dialog = function()
        return {
            add_label = function(_, text) message = text end,
            add_button = function() end, show = function() end, delete = function() end
        }
    end
    activate()
    deactivate()
    vlc.dialog = original_dialog
    os.remove(marker)
    assert(message and message:find(expected, 1, true), message or "No diagnostic")
    assert(vlc.playlist.status() == "stopped")
    assert(#vlc.playlist.get("playlist").children == 1)
end

local function check_windows_launcher()
    -- Check the Windows command without running cmd.exe on a Unix test host.
    local config, make_path, popen = package.config, vlc.strings.make_path, io.popen
    local filename = [[C:\Videos\café & %TEMP%.mp4]]
    package.config = "\\"
    vlc.strings.make_path = function() return filename end
    io.popen = function(command)
        assert(command:find([[start "" /b "%APPDATA%\vlc\boomerang-playback\venv\Scripts\python.exe"]], 1, true))
        local hex = assert(command:match(" %-%-hex%-path (%x+) <NUL$"))
        assert(hex:gsub("..", function(pair) return string.char(tonumber(pair, 16)) end) == filename)
        return {
            lines = function() return ("ERROR Windows test\r\n"):gmatch("[^\n]+") end,
            close = function() end
        }
    end
    check_error("windows", "Windows test")
    package.config, vlc.strings.make_path, io.popen = config, make_path, popen
end

local function test()
    dofile(vlc.config.userdatadir() .. "/lua/extensions/boomerang.lua")
    assert(descriptor().title == "Boomerang Playback")
    vlc.deactivate = deactivate
    vlc.dialog = function() error("Unexpected extension error dialog") end
    await(function() return vlc.input.item() and vlc.playlist.status() == "playing" end)
    local original = vlc.playlist.current()
    start()
    local stream = vlc.input.item()
    assert(#vlc.playlist.get("playlist").children == 2)
    wait(2000)
    assert(vlc.playlist.status() == "playing")
    assert(stream:stats().displayed_pictures > 10)
    vlc.playlist.pause()
    await(function() return vlc.playlist.status() == "paused" end)
    vlc.playlist.play()
    await(function() return vlc.playlist.status() == "playing" end)
    deactivate()
    await(function() return vlc.playlist.status() == "stopped" end)
    local items = vlc.playlist.get("playlist").children
    assert(#items == 1 and items[1].id == original)

    -- A lone clip is still available after it ends.
    await(function() return not vlc.input.item() end)
    check_error("missing", "exit 127")
    check_error("timeout", "Timed out")
    check_windows_launcher()
    start()
    deactivate()
    await(function() return not vlc.input.item() end)

    -- Starting from pause works. Switching tracks must not stop the new one.
    vlc.playlist.gotoitem(original)
    await(function() return vlc.input.item() and vlc.playlist.status() == "playing" end)
    vlc.playlist.pause()
    await(function() return vlc.playlist.status() == "paused" end)
    start()
    local other = vlc.strings.make_uri(os.getenv("HOME") .. "/other.mp4")
    vlc.playlist.add({{ path = other }})
    await(function()
        local item = vlc.input.item()
        return item and item:uri() == other
    end)
    input_changed()
    assert(vlc.playlist.status() == "playing")
    assert(#vlc.playlist.get("playlist").children == 2)

    -- The ordinary VLC Stop control must also remove the temporary item.
    start()
    vlc.playlist.stop()
    await(function() return not vlc.input.item() end)
    input_changed()
    assert(#vlc.playlist.get("playlist").children == 2)
    print("BOOMERANG TEST PASSED")
end

local ok, message = pcall(test)
if not ok then print("BOOMERANG TEST FAILED", message) end
vlc.misc.quit()
