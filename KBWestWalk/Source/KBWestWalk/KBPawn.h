#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "KBPawn.generated.h"

class USpringArmComponent;
class UCameraComponent;

// Orbit camera for the overview, rotate-only camera for interior viewpoints,
// with smooth flights between them.
UCLASS()
class KBWESTWALK_API AKBPawn : public APawn
{
	GENERATED_BODY()

public:
	AKBPawn();
	virtual void Tick(float DeltaSeconds) override;

	// Orbit around Focus (UE cm) at Distance (cm) with Yaw/Pitch (deg).
	void FlyToOrbit(const FVector& Focus, float Distance, float Yaw, float Pitch, float Seconds = 1.6f);
	// Stand at Eye (UE cm) looking Yaw/Pitch; rotate-only.
	void FlyToInterior(const FVector& Eye, float Yaw, float Pitch, float Fov, float Seconds = 1.6f);

	void AddOrbitInput(float DYaw, float DPitch);
	void AddZoomInput(float Steps);
	void AddPanInput(float DX, float DY);

	bool IsInterior() const { return bInterior; }
	bool IsFlying() const { return FlyAlpha < 1.f; }

	// limits for the orbit target (UE cm)
	FBox PanBounds = FBox(FVector(-20000, -20000, -2000), FVector(20000, 20000, 10000));

private:
	struct FCamState { FVector Focus; float Dist; float Yaw; float Pitch; float Fov; };
	FCamState Cur, From, To;
	float FlyAlpha = 1.f;
	float FlyTime = 1.f;
	bool bInterior = false;
	bool bTargetInterior = false;

	void Apply();

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USceneComponent> Root;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USpringArmComponent> Arm;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> Camera;
};
