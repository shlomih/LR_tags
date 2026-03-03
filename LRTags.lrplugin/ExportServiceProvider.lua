local LrTasks        = import 'LrTasks'
local LrFileUtils    = import 'LrFileUtils'
local LrPathUtils    = import 'LrPathUtils'
local LrDialogs      = import 'LrDialogs'
local LrPrefs        = import 'LrPrefs'

local json = dofile(LrPathUtils.child(_PLUGIN.path, "json.lua"))

local provider = {}

function provider.processRenderedPhotos(functionContext, exportContext)
  local prefs = LrPrefs.prefsForPlugin()
  local python = (prefs.python_path and prefs.python_path ~= '') and prefs.python_path or "python"
  local category = prefs.category_selection or "none"
  local lang = prefs.language_code or "en"

  for i, rendition in exportContext:renditions() do
    local success, pathOrMessage = rendition:waitForRender()

    if success then
      local scriptPath = LrPathUtils.child(_PLUGIN.path, 'tagger.py')
      local outPath    = LrPathUtils.child(_PLUGIN.path, 'tags_output.json')
      local logPath    = LrPathUtils.child(_PLUGIN.path, 'lrtags_debug.log')

      -- Redirect output (>) and errors (2>&1) to the log file
      local cmd = string.format('cmd.exe /C ""%s" "%s" "%s" "%s" "%s" "%s" > "%s" 2>&1"',
                  python, scriptPath, pathOrMessage, outPath, category, lang, logPath)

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
        -- If no JSON was created, something went wrong in Python
        local errorLog = LrFileUtils.exists(logPath) and LrFileUtils.readFile(logPath) or "No log created."
        LrDialogs.message("AI Tagging Failed", "Check lrtags_debug.log in your plugin folder.\n\nError: " .. errorLog)
      end
    end
  end
end

return provider
