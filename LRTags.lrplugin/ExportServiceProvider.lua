local LrTasks        = import 'LrTasks'
local LrFileUtils    = import 'LrFileUtils'
local LrPathUtils    = import 'LrPathUtils'
local LrDialogs      = import 'LrDialogs'
local LrPrefs        = import 'LrPrefs'

-- Robust way to load your json.lua file
local json = dofile(LrPathUtils.child(_PLUGIN.path, "json.lua"))

local provider = {}

function provider.processRenderedPhotos(functionContext, exportContext)
  local python = "C:\\Users\\osnat\\AppData\\Local\\Programs\\Python\\Python314\\python.exe"

  for i, rendition in exportContext:renditions() do
    local success, pathOrMessage = rendition:waitForRender()

    if success then
      local scriptPath = LrPathUtils.child(_PLUGIN.path, 'tagger.py')
      local outPath    = LrPathUtils.child(_PLUGIN.path, 'tags_output.json')

      -- 1. Run Python: This script updates the JPEG file (TARGET) directly
      local cmd = string.format('cmd.exe /C ""%s" "%s" "%s" "%s""', python, scriptPath, pathOrMessage, outPath)
      LrTasks.execute(cmd)

      -- 2. Update the Catalog: This updates the RAW/Original (SOURCE)
      if LrFileUtils.exists(outPath) then
        local content = LrFileUtils.readFile(outPath)
        local ok, data = pcall(json.decode, content)

        if ok and data and data.keywords then
          local catalog = rendition.photo.catalog
          catalog:withWriteAccessDo('AI Update Source', function()
            -- Set Caption on original RAW
            rendition.photo:setRawMetadata('caption', data.description or "")
            -- Add Keywords to original RAW
            for _, kw in ipairs(data.keywords) do
              local kwObj = catalog:createKeyword(kw, {}, true, nil, true)
              rendition.photo:addKeyword(kwObj)
            end
          end)
        end
      end
    end
  end
  LrDialogs.message("AI Tagging Complete", "Tags applied to both the Exported JPEG and the Source RAW.")
end

return provider
