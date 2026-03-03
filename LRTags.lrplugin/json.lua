-- json.lua — a minimal JSON library for Lua
-- Source: https://github.com/rxi/json.lua  (MIT License)
-- Drop this file into your .lrplugin folder and require it with: local json = require 'json'

local json = {}

-- ─── Encode ───────────────────────────────────────────────────────────────────

local encode

local escape_char_map = {
  ["\\"] = "\\\\", ["\""] = "\\\"", ["\b"] = "\\b",
  ["\f"] = "\\f",  ["\n"] = "\\n",  ["\r"] = "\\r", ["\t"] = "\\t",
}
local escape_char_map_inv = { ["\\/"] = "/" }
for k, v in pairs(escape_char_map) do escape_char_map_inv[v] = k end

local function escape_char(c)
  return escape_char_map[c] or string.format("\\u%04x", c:byte())
end

local function encode_nil()    return "null" end
local function encode_table(val, stack)
  local res = {}
  stack = stack or {}
  if stack[val] then error("circular reference") end
  stack[val] = true
  if val[1] ~= nil or next(val) == nil then
    local n = 0
    for k in pairs(val) do
      if type(k) ~= "number" then error("invalid table key") end
      n = math.max(n, k)
    end
    for i = 1, n do
      res[#res + 1] = encode(val[i], stack)
    end
    stack[val] = nil
    return "[" .. table.concat(res, ",") .. "]"
  else
    for k, v in pairs(val) do
      if type(k) ~= "string" then error("invalid table key") end
      res[#res + 1] = encode(k, stack) .. ":" .. encode(v, stack)
    end
    stack[val] = nil
    return "{" .. table.concat(res, ",") .. "}"
  end
end

local type_func_map = {
  ["nil"]     = encode_nil,
  ["boolean"] = tostring,
  ["number"]  = tostring,
  ["string"]  = function(v) return '"' .. v:gsub('[%z\1-\31\\"]', escape_char) .. '"' end,
  ["table"]   = encode_table,
}

encode = function(val, stack)
  local t = type(val)
  local f = type_func_map[t]
  if f then return f(val, stack) end
  error("unexpected type '" .. t .. "'")
end

function json.encode(val) return encode(val) end

-- ─── Decode ───────────────────────────────────────────────────────────────────

local parse

local function create_set(...)
  local res = {}
  for _, v in ipairs({...}) do res[v] = true end
  return res
end

local space_chars  = create_set(" ", "\t", "\r", "\n")
local delim_chars  = create_set(" ", "\t", "\r", "\n", "]", "}", ",")
local escape_chars = create_set("\\", "/", '"', "b", "f", "n", "r", "t", "u")
local literals     = create_set("true", "false", "null")
local literal_map  = { ["true"] = true, ["false"] = false, ["null"] = nil }

local function next_char(str, idx, set, negate)
  for i = idx, #str do
    if set[str:sub(i, i)] ~= negate then return i end
  end
  return #str + 1
end

local function decode_error(str, idx, msg)
  local line = 1
  local col  = 1
  for i = 1, idx - 1 do
    col = col + 1
    if str:sub(i, i) == "\n" then line = line + 1; col = 1 end
  end
  error(string.format("%s at line %d col %d", msg, line, col))
end

local function codepoint_to_utf8(n)
  local f = math.floor
  if n <= 0x7f   then return string.char(n) end
  if n <= 0x7ff  then return string.char(f(n/64)+192, n%64+128) end
  if n <= 0xffff then return string.char(f(n/4096)+224, f(n%4096/64)+128, n%64+128) end
  if n <= 0x10ffff then
    return string.char(f(n/262144)+240, f(n%262144/4096)+128, f(n%4096/64)+128, n%64+128)
  end
  error(string.format("invalid unicode codepoint '%x'", n))
end

local function parse_unicode_escape(s)
  local n1 = tonumber(s:sub(1, 4), 16)
  local n2 = tonumber(s:sub(7, 10), 16)
  if n2 then
    return codepoint_to_utf8((n1 - 0xd800) * 0x400 + (n2 - 0xdc00) + 0x10000)
  else
    return codepoint_to_utf8(n1)
  end
end

local function parse_string(str, i)
  local has_unicode_escape = false
  local has_surrogate_escape = false
  local has_escape = false
  local last
  for j = i + 1, #str do
    local c = str:sub(j, j)
    if c == "\\" then
      local next = str:sub(j + 1, j + 1)
      if next == "u" then
        local hex = str:sub(j + 2, j + 5)
        if not hex:match("%x%x%x%x") then decode_error(str, j, "invalid unicode escape") end
        if hex:sub(1, 2):lower() == "d8" then has_surrogate_escape = true
        else has_unicode_escape = true end
      else
        local unesc = escape_char_map_inv[c .. next]
        if not unesc then decode_error(str, j, "invalid escape char '" .. next .. "'") end
        has_escape = true
      end
    elseif c == '"' then
      local s = str:sub(i + 1, j - 1)
      if has_surrogate_escape then
        s = s:gsub("\\u[dD][89aAbB]..\\u....", parse_unicode_escape)
      end
      if has_unicode_escape then
        s = s:gsub("\\u....", parse_unicode_escape)
      end
      if has_escape then
        s = s:gsub("\\.", escape_char_map_inv)
      end
      return s, j + 1
    end
  end
  decode_error(str, i, "expected closing quote for string")
end

local function parse_number(str, i)
  local x = next_char(str, i, delim_chars)
  local s = str:sub(i, x - 1)
  local n = tonumber(s)
  if not n then decode_error(str, i, "invalid number '" .. s .. "'") end
  return n, x
end

local function parse_literal(str, i)
  local x = next_char(str, i, delim_chars)
  local word = str:sub(i, x - 1)
  if not literals[word] then decode_error(str, i, "invalid literal '" .. word .. "'") end
  return literal_map[word], x
end

local function parse_array(str, i)
  local res = {}
  local n   = 1
  i = i + 1
  while true do
    local x
    i = next_char(str, i, space_chars, true)
    if str:sub(i, i) == "]" then return res, i + 1 end
    x, i = parse(str, i)
    res[n] = x
    n = n + 1
    i = next_char(str, i, space_chars, true)
    local chr = str:sub(i, i)
    i = i + 1
    if chr == "]" then return res, i end
    if chr ~= "," then decode_error(str, i, "expected ']' or ','") end
  end
end

local function parse_object(str, i)
  local res = {}
  i = i + 1
  while true do
    local key, val
    i = next_char(str, i, space_chars, true)
    if str:sub(i, i) == "}" then return res, i + 1 end
    if str:sub(i, i) ~= '"' then decode_error(str, i, "expected string for key") end
    key, i = parse(str, i)
    i = next_char(str, i, space_chars, true)
    if str:sub(i, i) ~= ":" then decode_error(str, i, "expected ':'") end
    i = next_char(str, i + 1, space_chars, true)
    val, i = parse(str, i)
    res[key] = val
    i = next_char(str, i, space_chars, true)
    local chr = str:sub(i, i)
    i = i + 1
    if chr == "}" then return res, i end
    if chr ~= "," then decode_error(str, i, "expected '}' or ','") end
  end
end

local char_func_map = {
  ['"'] = parse_string, ["0"] = parse_number, ["1"] = parse_number,
  ["2"] = parse_number, ["3"] = parse_number, ["4"] = parse_number,
  ["5"] = parse_number, ["6"] = parse_number, ["7"] = parse_number,
  ["8"] = parse_number, ["9"] = parse_number, ["-"] = parse_number,
  ["t"] = parse_literal, ["f"] = parse_literal, ["n"] = parse_literal,
  ["["] = parse_array,  ["{"] = parse_object,
}

parse = function(str, i)
  local chr = str:sub(i, i)
  local f = char_func_map[chr]
  if f then return f(str, i) end
  decode_error(str, i, "unexpected character '" .. chr .. "'")
end

function json.decode(str)
  if type(str) ~= "string" then error("expected argument of type string, got " .. type(str)) end
  local res, idx = parse(str, next_char(str, 1, space_chars, true))
  idx = next_char(str, idx, space_chars, true)
  if idx <= #str then decode_error(str, idx, "trailing garbage") end
  return res
end

return json
