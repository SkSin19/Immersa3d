using UnrealBuildTool;

public class KBWestWalkTarget : TargetRules
{
	public KBWestWalkTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("KBWestWalk");
	}
}
