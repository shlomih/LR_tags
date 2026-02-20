local LrView    = import 'LrView'
local LrPrefs   = import 'LrPrefs'
local LrDialogs = import 'LrDialogs'
local LrTasks   = import 'LrTasks'

local prefs = LrPrefs.prefsForPlugin()

local provider = {}

function provider.sectionsForTopOfDialog(f, _)
  return {
    {
      title = 'LR Tags — Settings (FREE Gemini)',

      -- ── Google API Key Help ─────────────────────
      f:row {
        spacing = f:label_spacing(),
        f:static_text {
          title = 'Google API Key:',
          width = LrView.share 'label_width',
        },
        f:static_text {
          title = 'Place your API key in "vision_key.txt" inside the plugin folder.',
          text_color = import 'LrColor' (0.5, 0.5, 0.5),
        },
      },

      -- ── Python path input field ───
      f:row {
        spacing = f:label_spacing(),
        f:static_text {
          title = 'Python path:',
          width = LrView.share 'label_width',
        },
        f:edit_field {
          value = LrView.bind { key = 'python_path', bind_to_object = prefs },
          width_in_chars = 50,
          placeholder_string = 'C:\\Users\\...\\python.exe',
        },
      },

      -- ── Test button ────────────────────────
      f:row {
        spacing = f:label_spacing(),
        f:static_text { title = '', width = LrView.share 'label_width' },
        f:push_button {
          title = 'Test Python Connection',
          action = function()
            local python = (prefs.python_path and prefs.python_path ~= '')
                           and prefs.python_path or 'python'

            -- Run a quick check
            LrTasks.startAsyncTask(function()
                local result = LrTasks.execute('"' .. python .. '" --version')
                if result == 0 then
                  LrDialogs.message('Success', 'Python found! You are ready to export.', 'info')
                else
                  LrDialogs.message('Error', 'Could not find Python at that path.\nDouble check the path and try again.', 'critical')
                end
            end)
          end,
        },
      },
    },
  }
end

return provider