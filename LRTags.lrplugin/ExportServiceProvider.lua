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
    local isWin = LrView.osFactory():isWin()

    -- On Mac, the default is usually 'python3'. On Windows, 'python'.
    local defaultPython = isWin and "python" or "python3"
    local python = (prefs.python_path and prefs.python_path ~= '') and prefs.python_path or defaultPython

    local category = prefs.category_selection or "none"
    local lang = prefs.language_code or "en"

    for i, rendition in exportContext:renditions() do
        local success, pathOrMessage = rendition:waitForRender()

        if success then
            local scriptPath = LrPathUtils.child(_PLUGIN.path, 'tagger.py')
            local outPath    = LrPathUtils.child(_PLUGIN.path, 'tags_output.json')
            local logPath    = LrPathUtils.child(_PLUGIN.path, 'lrtags_debug.log')

            -- Construct command. Mac uses direct execution; Windows needs cmd /C and extra quotes.
            local cmd
            if isWin then
                -- Windows: Wrapped in extra quotes for space handling in paths
                cmd = string.format('cmd.exe /C ""%s" "%s" "%s" "%s" "%s" "%s" > "%s" 2>&1"',
                      python, scriptPath, pathOrMessage, outPath, category, lang, logPath)
            else
                -- macOS: Direct call, redirecting output to log
                cmd = string.format('"%s" "%s" "%s" "%s" "%s" "%s" > "%s" 2>&1',
                      python, scriptPath, pathOrMessage, outPath, category, lang, logPath)
            end

            LrTasks.execute(cmd)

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
                    end)
                end
                LrFileUtils.delete(outPath)
            else
                local errorLog = LrFileUtils.exists(logPath) and LrFileUtils.readFile(logPath) or "No log created."
                -- Only show dialog if it actually failed to find tags
                if not LrFileUtils.exists(outPath) then
                    LrDialogs.message("AI Tagging Failed", "Check lrtags_debug.log.\n\nError: " .. errorLog)
                end
            end
        end
    end
end

return provider
