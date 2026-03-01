local LrTasks        = import 'LrTasks'
local LrFileUtils    = import 'LrFileUtils'
local LrPathUtils    = import 'LrPathUtils'
local LrDialogs      = import 'LrDialogs'
local LrPrefs        = import 'LrPrefs'

-- Load the json library locally
local json = dofile(LrPathUtils.child(_PLUGIN.path, "json.lua"))

local provider = {}

function provider.processRenderedPhotos(functionContext, exportContext)
  local prefs = LrPrefs.prefsForPlugin()
  local python = prefs.python_path or "python"
  local category = prefs.category_selection or "none"

  for i, rendition in exportContext:renditions() do
    local success, pathOrMessage = rendition:waitForRender()

    if success then
      local scriptPath = LrPathUtils.child(_PLUGIN.path, 'tagger.py')
      local outPath    = LrPathUtils.child(_PLUGIN.path, 'tags_output.json')

      -- Run Python and pass the Category as the 3rd argument
      local cmd = string.format('cmd.exe /C ""%s" "%s" "%s" "%s" "%s""', python, scriptPath, pathOrMessage, outPath, category)
      LrTasks.execute(cmd)

      -- Update the Catalog (Source Photo)
      if LrFileUtils.exists(outPath) then
        local content = LrFileUtils.readFile(outPath)
        local ok, data = pcall(json.decode, content)

        if ok and data and data.keywords then
          local catalog = rendition.photo.catalog
          catalog:withWriteAccessDo('AI Update Source', function()
            rendition.photo:setRawMetadata('caption', data.description or "")
            -- Add Keywords
            for _, kw in ipairs(data.keywords) do
              local kwObj = catalog:createKeyword(kw, {}, true, nil, true)
              rendition.photo:addKeyword(kwObj)
            end
          end)
        end
      end
    end
  end
  LrDialogs.message("AI Tagging Complete", "Category tags and AI tags applied.")
end

return provider
