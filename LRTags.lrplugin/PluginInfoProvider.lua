local LrView    = import 'LrView'
local LrPrefs   = import 'LrPrefs'
local LrDialogs = import 'LrDialogs'
local LrTasks   = import 'LrTasks'

local prefs = LrPrefs.prefsForPlugin()

local provider = {}

function provider.sectionsForTopOfDialog(f, _)
  return {
    {
      title = 'LR Tags — Settings (Gemini AI)',

      -- ── Google API Key Help ──
      f:row {
        spacing = f:label_spacing(),
        f:static_text {
            title = 'Google API Key:',
            width = LrView.share 'label_width',
        },
        f:static_text {
            title = 'Create "vision_key.txt" in the plugin folder and paste your key.',
            text_color = import 'LrColor' (0.5, 0.5, 0.5),
        },
      },

      -- ── CATEGORY SELECTION (New) ──
      f:row {
        spacing = f:label_spacing(),
        f:static_text {
            title = "Default Category:",
            width = LrView.share 'label_width',
        },
        f:popup_menu {
            value = LrView.bind 'category_selection',
            items = {
                { title = "None (AI Only)", value = "none" },
                { title = "Wildlife (Adds: expeditions, nature)", value = "wildlife" },
                { title = "Sports (Adds: action, competition)", value = "sports" },
            },
        },
      },

      -- ── Python path ──
      f:row {
        spacing = f:label_spacing(),
        f:static_text {
          title = 'Python path:',
          width = LrView.share 'label_width',
        },
        f:edit_field {
          value = LrView.bind { key = 'python_path', bind_to_object = prefs },
          width_in_chars = 50,
        },
      },

      -- ── Test button ──
      f:row {
        spacing = f:label_spacing(),
        f:static_text { title = '', width = LrView.share 'label_width' },
        f:push_button {
          title = 'Test Python Connection',
          action = function()
            local python = (prefs.python_path and prefs.python_path ~= '') and prefs.python_path or 'python'
            LrTasks.startAsyncTask(function()
                local result = LrTasks.execute('"' .. python .. '" --version')
                if result == 0 then
                  LrDialogs.message('Success', 'Python found!', 'info')
                else
                  LrDialogs.message('Error', 'Python not found.', 'critical')
                end
            end)
          end,
        },
      },
    },
  }
end

return provider
