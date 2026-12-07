using UnrealBuildTool;

public class KBWestWalk : ModuleRules
{
	public KBWestWalk(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "InputCore",
			"ProceduralMeshComponent", "Json", "JsonUtilities",
			"Slate", "SlateCore"
		});
	}
}
