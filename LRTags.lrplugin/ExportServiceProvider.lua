local LrTasks        = import 'LrTasks'
local LrFileUtils    = import 'LrFileUtils'
local LrPathUtils    = import 'LrPathUtils'
local LrDialogs      = import 'LrDialogs'
local LrPrefs        = import 'LrPrefs'
local LrView         = import 'LrView'

-- Load JSON utility
local json = dofile(LrPathUtils.child(_PLUGIN.path, "json.lua"))

local provider = {}

function provider.processRenderedPhotos(functionContext, exportContext)
    local prefs = LrPrefs.prefsForPlugin()
    -- Use the global WIN_ENV instead of the osFactory method for better stability
    local isWin = WIN_ENV

    -- On Mac, the default is usually 'python3'. On Windows, 'python'.
    local defaultPython = isWin and "python" or "python3"
    local python = (prefs.python_path and prefs.python_path ~= '') and prefs.python_path or defaultPython

    local category = prefs.category_selection or "none"
    local lang = prefs.language_code or "en"

    -- Show the failure dialog at most once per export, not once per photo
    local errorShown = false
    local taggedCount = 0
    local failedNames = {}

    -- Exports can run at the same time, so every photo gets its own scratch files.
    -- The address of a live table is unique inside Lightroom.
    local runToken = {}
    local runId = os.time() .. "_" .. string.gsub(tostring(runToken), "%W", "")
    local tempDir = LrPathUtils.getStandardFilePath('temp')
    local logPath = LrPathUtils.child(_PLUGIN.path, 'lrtags_debug.log')

    for i, rendition in exportContext:renditions() do
        local success, pathOrMessage = rendition:waitForRender()

        if success then
            local scriptPath = LrPathUtils.child(_PLUGIN.path, 'tagger.py')
            local scratch    = LrPathUtils.child(tempDir, "lrtags_" .. runId .. "_" .. i)
            local outPath    = scratch .. ".json"
            local runLogPath = scratch .. ".log"

            -- Construct command. Mac uses direct execution; Windows needs cmd /C and extra quotes.
            local cmd
            if isWin then
                -- Windows: Wrapped in extra quotes for space handling in paths
                cmd = string.format('cmd.exe /C ""%s" "%s" "%s" "%s" "%s" "%s" > "%s" 2>&1"',
                      python, scriptPath, pathOrMessage, outPath, category, lang, runLogPath)
            else
                -- macOS: Direct call, redirecting output to log
                cmd = string.format('"%s" "%s" "%s" "%s" "%s" "%s" > "%s" 2>&1',
                      python, scriptPath, pathOrMessage, outPath, category, lang, runLogPath)
            end

            LrTasks.execute(cmd)

            local errorLog = LrFileUtils.exists(runLogPath)
                and LrFileUtils.readFile(runLogPath) or "No log created."

            -- Keep the latest log in the plugin folder. If that file is in use,
            -- leave this log where it is.
            local shownLog = logPath
            if LrFileUtils.exists(logPath) then LrFileUtils.delete(logPath) end
            if LrFileUtils.exists(logPath) or not LrFileUtils.move(runLogPath, logPath) then
                shownLog = runLogPath
            end

            local tagged = false
            if LrFileUtils.exists(outPath) then
                local content = LrFileUtils.readFile(outPath)
                local ok, data = pcall(json.decode, content)

                if ok and data and data.keywords then
                    local photo = rendition.photo
                    photo.catalog:withWriteAccessDo('AI Metadata Update', function()
                        photo:setRawMetadata('caption', data.description or "")
                        for _, kw in ipairs(data.keywords) do
                            local kwObj = photo.catalog:createKeyword(kw, {}, true, nil, true)
                            photo:addKeyword(kwObj)
                        end
                        tagged = true
                    end, { timeout = 60 }) -- wait if another export is writing to the catalog
                end
                LrFileUtils.delete(outPath)
                if shownLog == runLogPath and LrFileUtils.exists(runLogPath) then
                    LrFileUtils.delete(runLogPath)
                end
            else
                if not errorShown then
                    errorShown = true
                    -- Prefer the short actionable "ERROR:" line over the raw traceback
                    local short = string.match(errorLog, "ERROR: (.-)\nTraceback")
                                  or string.match(errorLog, "ERROR: (.*)")
                                  or errorLog
                    if #short > 800 then short = string.sub(short, 1, 800) .. "\n..." end

                    LrDialogs.message(
                        "AI Tagging Failed",
                        short .. "\n\nFull details: " .. shownLog
                    )
                end
            end

            if tagged then
                taggedCount = taggedCount + 1
            else
                failedNames[#failedNames + 1] = LrPathUtils.leafName(pathOrMessage)
            end
        end
    end

    -- Tagging goes on after the JPEGs are saved, so say when it is really done.
    -- Skipped when the error dialog above already said everything.
    local failCount = #failedNames
    if taggedCount > 0 or failCount > 1 or (failCount == 1 and not errorShown) then
        local summary = "Photos tagged: " .. taggedCount
        if failCount > 0 then
            summary = summary .. "\nNot tagged: " .. failCount .. "\n\n"
                .. table.concat(failedNames, "\n", 1, math.min(failCount, 15))
            if failCount > 15 then summary = summary .. "\n..." end
            summary = summary .. "\n\nExport these photos again to tag them."
        end
        -- Separate task, so the export can finish while the message is open
        LrTasks.startAsyncTask(function()
            if failCount > 0 then
                LrDialogs.message("AI Tagging Finished", summary, "warning")
            else
                LrDialogs.messageWithDoNotShow({
                    message = "AI Tagging Finished",
                    info = summary,
                    actionPrefKey = "lrtags_finished",
                })
            end
        end)
    end
end

return provider
