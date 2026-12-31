-- Pure as the player has it, with a lower exposure. The city is full of trees: Pure takes their shade for a dark day,
-- opens the exposure, and everything in the sun turns white. game.ps1 puts this next to Pure's own script, which it only calls.
local EXPOSURE = 0.35  -- share of Pure's own target; lower is darker. At 0.6 a sunlit road measured 161 of 255, in a sunny street photo 106 to 141

dofile(pure.script.getFolder() .. "\\pure.lua")

local init = init_pure_script
function init_pure_script()
    local tools = pure.script.tools
    local handle = tools.handleExposure
    tools.handleExposure = function(mode, p)
        if p and p.target then p.target = p.target * EXPOSURE end
        if p and p.minimumexposure then p.minimumexposure = p.minimumexposure * EXPOSURE end
        return handle(mode, p)
    end
    init()
    tools.handleExposure = handle
end
