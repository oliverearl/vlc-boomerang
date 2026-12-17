-- Boomerang Playback for VLC 3.x
local title = "Boomerang Playback"
local session, dialog

function descriptor()
    return {
        title = title,
        shortdesc = title,
        description = "Loop the current local video forwards and backwards without sound.",
        version = "0.2.0",
        capabilities = { "input-listener" }
    }
end

function close()
    vlc.deactivate()
end

local function show_error(message)
    vlc.msg.err(title .. ": " .. message)
    dialog = vlc.dialog(title)
    dialog:add_label(message, 1, 1)
    dialog:add_button("Close", close, 1, 2)
    dialog:show()
end

local function quote(value)
    -- io.popen uses /bin/sh. Quote every path, including embedded apostrophes.
    return "'" .. value:gsub("'", "'\\''") .. "'"
end

local function read_startup(pipe)
    -- A launcher or codec may print a warning before the helper's status line.
    for line in pipe:lines() do
        line = line:gsub("\r$", "")
        local fps, url = line:match("^OK (%d+%.%d+) (http://127%.0%.0%.1:%d+/%x+%.mjpg)$")
        if url then return { url = url, fps = fps } end
        local message = line:match("^ERROR (.+)")
        if message then return nil, message end
        local code = tonumber(line:match("^EXIT (%d+)$"))
        if code == 142 then
            return nil, "Timed out waiting for the first two frames (8 seconds). Try a local copy."
        elseif code == 126 or code == 127 or code == 2 then
            return nil, "Cannot launch the installed Python helper (exit " .. code .. "). Run the installer again."
        elseif code then
            return nil, "The helper exited before starting playback (exit " .. code .. ")."
        elseif line:match("^OK ") then
            return nil, "Unexpected playback response. Update both the extension and its helper."
        end
    end
    return nil, "The helper closed without a response. Run check.py in the project folder."
end

local function launch_command(path, windows)
    if windows then
        -- START returns immediately. Only pass hex to cmd.exe so even %VAR%
        -- and shell operators in a filename are treated as literal UTF-8.
        local hex = path:gsub(".", function(c) return string.format("%02x", c:byte()) end)
        local dir = [[%APPDATA%\vlc\boomerang-playback\]]
        return 'start "" /b "' .. dir .. 'venv\\Scripts\\python.exe" -I -X utf8 "' ..
            dir .. 'boomerang.py" --hex-path ' .. hex .. ' <NUL'
    end
    local dir = vlc.config.userdatadir() .. "/boomerang-playback"
    -- Python can fail before running the script under VLC's macOS locale.
    -- Use a portable locale for this child only and keep UTF-8 filenames.
    local helper = "LC_ALL=C LANG=C " .. quote(dir .. "/venv/bin/python3") .. " -I -X utf8 " ..
        quote(dir .. "/boomerang.py") .. " " .. quote(path)
    -- Run in the background so closing the startup pipe never waits for
    -- playback to finish. Report failures even if Python cannot start.
    return "( " .. helper .. " || printf '\\nEXIT %s\\n' \"$?\" ) </dev/null &"
end

local function start_helper(path, windows)
    local pipe = io.popen(launch_command(path, windows), "r")
    if not pipe then return nil, "VLC could not open a pipe to the playback helper." end
    local stream, message = read_startup(pipe)
    pipe:close()
    return stream, message
end

function activate()
    local status = vlc.playlist.status()
    local item = vlc.input.item()
    -- A short clip can finish before the user reaches the Extensions menu.
    if not item and status == "stopped" then
        local entries = vlc.playlist.get("playlist").children or {}
        if #entries == 1 then item = entries[1].item end
    end
    local uri = item and item:uri()
    local path = uri and uri:match("^file:///") and vlc.strings.make_path(uri)
    local windows = package.config:sub(1, 1) == "\\"
    local absolute = windows and "^%a:[/\\]" or "^/"
    if not path or not path:match(absolute) then
        return show_error("Open a local video, then select Boomerang Playback.")
    end

    -- Don't let a short clip finish while the helper opens it.
    local source = vlc.playlist.current()
    local playing = status == "playing"
    if playing then vlc.playlist.pause() end
    local stream, message = start_helper(path, windows)
    local stopped = vlc.playlist.status() == "stopped"
    if vlc.playlist.current() ~= source or stopped ~= (status == "stopped") then
        return vlc.deactivate()
    end
    if stream then
        local added = vlc.playlist.add({{
            path = stream.url,
            name = title .. " — " .. (item:name() or "Video"),
            options = { "demux=mjpeg", "mjpeg-fps=" .. stream.fps, "network-caching=300" }
        }})
        if added == 1 then
            session = stream
            session.source = uri
            return
        end
        message = "VLC could not open the playback stream."
    end
    if playing and vlc.playlist.status() == "paused" then vlc.playlist.play() end
    show_error(message)
end

function input_changed()
    if not session then return end
    local item = vlc.input.item()
    local uri = item and item:uri()
    if uri == session.url then
        session.started = true
    elseif session.started or (uri and uri ~= session.source) then
        -- Ignore the empty input between the original clip and our stream.
        vlc.deactivate()
    end
end

function deactivate()
    if dialog then
        dialog:delete()
        dialog = nil
    end
    if not session then return end
    local url = session.url
    session = nil
    -- Only remove this activation's temporary item, even after a track change.
    for _, item in ipairs(vlc.playlist.get("playlist").children or {}) do
        if item.path == url then
            if vlc.playlist.current() == item.id then vlc.playlist.stop() end
            vlc.playlist.delete(item.id)
            break
        end
    end
end
