using UnrealBuildTool;

public class KBWestWalkEditorTarget : TargetRules
{
	public KBWestWalkEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("KBWestWalk");
	}
}
