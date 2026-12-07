#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "KBData.h"
#include "KBPlayerController.generated.h"

class AKBShopVolume;
class AKBPawn;
class SKBHud;

UENUM()
enum class EKBMode : uint8 { Exterior, GroundFloor, Interior };

UCLASS()
class KBWESTWALK_API AKBPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AKBPlayerController();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void PlayerTick(float DeltaTime) override;

	// called by shop volumes
	void OnShopHovered(AKBShopVolume* Shop);
	void OnShopClicked(AKBShopVolume* Shop);

	// UI actions
	void GoExterior();
	void GoGroundFloor();
	void GoViewpoint(int32 Index);
	void WalkIntoSelected();
	void ClearSelection();
	void QuitShowcase();
	int32 GetActiveViewpoint() const { return ActiveViewpoint; }

	EKBMode GetMode() const { return Mode; }
	const FKBData& GetData() const { return Data; }
	AKBShopVolume* GetSelected() const { return Selected.Get(); }
	AKBShopVolume* GetHovered() const { return Hovered.Get(); }
	FString GetLoadError() const { return LoadError; }
	int32 CountStatus(const FString& Status) const;

private:
	void LoadAndSpawn();
	void SetAboveHidden(bool bHide);
	void SetVolumesVisible(bool bOn);
	AKBPawn* KBPawn() const;

	FKBData Data;
	FString LoadError;
	EKBMode Mode = EKBMode::Exterior;

	UPROPERTY()
	TArray<TObjectPtr<AKBShopVolume>> Volumes;

	struct FAboveActor { TWeakObjectPtr<AActor> Actor; FVector Home; };
	TArray<FAboveActor> Above;
	bool bAboveHidden = false;
	TWeakObjectPtr<class APostProcessVolume> PPV;
	void SetExposure(float MinEV, float MaxEV);

	TWeakObjectPtr<AKBShopVolume> Hovered;
	TWeakObjectPtr<AKBShopVolume> Selected;

	TSharedPtr<SKBHud> Hud;
	FVector2D LastMouse = FVector2D::ZeroVector;
	FVector2D PressMouse = FVector2D::ZeroVector;
	bool bDragging = false;
	bool bNeedInitialView = true;
	int32 ActiveViewpoint = -1;     // which walk-through button is lit (-1 = none)

	// -KBShots: automatic screenshot tour (Saved/Screenshots/...), then quit
	void TickShots(float DeltaTime);
	bool bShots = false;
	int32 ShotStep = -1;
	int32 ShotPhase = 0;
	float ShotTimer = 0.f;
};
