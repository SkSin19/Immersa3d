#include "KBGameMode.h"
#include "KBPawn.h"
#include "KBPlayerController.h"
#include "GameFramework/HUD.h"

AKBGameMode::AKBGameMode()
{
	DefaultPawnClass = AKBPawn::StaticClass();
	PlayerControllerClass = AKBPlayerController::StaticClass();
	HUDClass = AHUD::StaticClass();
}
