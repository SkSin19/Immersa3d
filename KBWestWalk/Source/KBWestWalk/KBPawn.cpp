#include "KBPawn.h"
#include "GameFramework/SpringArmComponent.h"
#include "Camera/CameraComponent.h"

AKBPawn::AKBPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
	Arm = CreateDefaultSubobject<USpringArmComponent>(TEXT("Arm"));
	Arm->SetupAttachment(Root);
	Arm->bDoCollisionTest = false;
	Arm->bEnableCameraLag = false;
	Arm->bUsePawnControlRotation = false;
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Arm, USpringArmComponent::SocketName);
	Camera->PostProcessSettings.bOverride_MotionBlurAmount = true;
	Camera->PostProcessSettings.MotionBlurAmount = 0.f;

	Cur = { FVector(6500, -7000, 0), 22000.f, -60.f, -28.f, 60.f };
	From = To = Cur;
}

static float EaseInOut(float A) { return A < 0.5f ? 4 * A * A * A : 1 - FMath::Pow(-2 * A + 2, 3) / 2; }

void AKBPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (FlyAlpha < 1.f)
	{
		FlyAlpha = FMath::Min(1.f, FlyAlpha + DeltaSeconds / FlyTime);
		const float E = EaseInOut(FlyAlpha);
		// fly through camera positions (not foci) so interior <-> orbit transitions don't swing wildly
		auto Eye = [](const FCamState& S) {
			return S.Focus - FRotator(S.Pitch, S.Yaw, 0).Vector() * S.Dist;
		};
		const FVector EyeA = Eye(From), EyeB = Eye(To);
		const FVector EyeNow = FMath::Lerp(EyeA, EyeB, E);
		Cur.Yaw = From.Yaw + FMath::FindDeltaAngleDegrees(From.Yaw, To.Yaw) * E;
		Cur.Pitch = FMath::Lerp(From.Pitch, To.Pitch, E);
		Cur.Dist = FMath::Lerp(From.Dist, To.Dist, E);
		Cur.Fov = FMath::Lerp(From.Fov, To.Fov, E);
		Cur.Focus = EyeNow + FRotator(Cur.Pitch, Cur.Yaw, 0).Vector() * Cur.Dist;
		if (FlyAlpha >= 1.f) { Cur = To; bInterior = bTargetInterior; }
	}
	Apply();
}

void AKBPawn::Apply()
{
	SetActorLocation(Cur.Focus);
	Arm->TargetArmLength = Cur.Dist;
	Arm->SetWorldRotation(FRotator(Cur.Pitch, Cur.Yaw, 0));
	Camera->SetFieldOfView(Cur.Fov);
}

void AKBPawn::FlyToOrbit(const FVector& Focus, float Distance, float Yaw, float Pitch, float Seconds)
{
	From = Cur;
	To = { Focus, Distance, Yaw, FMath::Clamp(Pitch, -89.f, -5.f), 60.f };
	FlyTime = FMath::Max(0.05f, Seconds); FlyAlpha = 0.f;
	bTargetInterior = false; bInterior = false;
}

void AKBPawn::FlyToInterior(const FVector& EyePos, float Yaw, float Pitch, float Fov, float Seconds)
{
	From = Cur;
	// interior = tiny arm so the pivot is the eye
	To = { EyePos + FRotator(Pitch, Yaw, 0).Vector() * 10.f, 10.f, Yaw, Pitch, Fov };
	FlyTime = FMath::Max(0.05f, Seconds); FlyAlpha = 0.f;
	bTargetInterior = true;
}

void AKBPawn::AddOrbitInput(float DYaw, float DPitch)
{
	if (IsFlying()) return;
	Cur.Yaw += DYaw;
	if (bInterior)
	{
		// rotate in place around the eye
		const FVector EyePos = Cur.Focus - FRotator(Cur.Pitch, Cur.Yaw - DYaw, 0).Vector() * Cur.Dist;
		Cur.Pitch = FMath::Clamp(Cur.Pitch + DPitch, -60.f, 50.f);
		Cur.Focus = EyePos + FRotator(Cur.Pitch, Cur.Yaw, 0).Vector() * Cur.Dist;
	}
	else
	{
		Cur.Pitch = FMath::Clamp(Cur.Pitch + DPitch, -88.f, -4.f);
	}
}

void AKBPawn::AddZoomInput(float Steps)
{
	if (IsFlying()) return;
	if (bInterior)
	{
		Cur.Fov = FMath::Clamp(Cur.Fov - Steps * 4.f, 35.f, 95.f);
		return;
	}
	Cur.Dist = FMath::Clamp(Cur.Dist * FMath::Pow(0.88f, Steps), 1500.f, 60000.f);
}

void AKBPawn::AddPanInput(float DX, float DY)
{
	if (IsFlying() || bInterior) return;
	const FRotator YawOnly(0, Cur.Yaw, 0);
	const float Scale = Cur.Dist * 0.0015f;
	FVector F = Cur.Focus + (YawOnly.RotateVector(FVector::RightVector) * -DX + YawOnly.RotateVector(FVector::ForwardVector) * DY) * Scale;
	Cur.Focus = PanBounds.GetClosestPointTo(F);
}
