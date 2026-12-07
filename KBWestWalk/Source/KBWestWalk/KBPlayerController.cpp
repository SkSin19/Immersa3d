#include "KBPlayerController.h"
#include "KBShopVolume.h"
#include "KBPawn.h"
#include "KBHud.h"
#include "EngineUtils.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Engine.h"
#include "Misc/Paths.h"
#include "Widgets/SWeakWidget.h"
#include "UnrealClient.h"
#include "Misc/CommandLine.h"
#include "Engine/PostProcessVolume.h"

static const FName TagAbove(TEXT("KB_Above"));
static const FName TagFocus(TEXT("KB_Focus"));

AKBPlayerController::AKBPlayerController()
{
	bShowMouseCursor = true;
	bEnableClickEvents = true;
	bEnableMouseOverEvents = true;
	DefaultMouseCursor = EMouseCursor::Default;
	PrimaryActorTick.bCanEverTick = true;
}

AKBPawn* AKBPlayerController::KBPawn() const { return Cast<AKBPawn>(GetPawn()); }

void AKBPlayerController::BeginPlay()
{
	Super::BeginPlay();
	// dev builds print engine debug text (e.g. Lumen surface-cache notes) over the picture: keep the view clean
	ConsoleCommand(TEXT("DisableAllScreenMessages"));
	FInputModeGameAndUI InputMode;
	InputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	InputMode.SetHideCursorDuringCapture(false);
	SetInputMode(InputMode);

	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		if (It->ActorHasTag(TagAbove)) Above.Add({ *It, It->GetActorLocation() });
	for (TActorIterator<APostProcessVolume> It(GetWorld()); It; ++It) { PPV = *It; break; }

	LoadAndSpawn();

	if (GEngine && GEngine->GameViewport)
	{
		Hud = SNew(SKBHud).Owner(TWeakObjectPtr<AKBPlayerController>(this));
		GEngine->GameViewport->AddViewportWidgetContent(SNew(SWeakWidget).PossiblyNullContent(Hud.ToSharedRef()), 10);
	}
	if (KBPawn()) { GoExterior(); bNeedInitialView = false; }
	bShots = FParse::Param(FCommandLine::Get(), TEXT("KBShots"));
	ShotTimer = 12.f;   // first view: let shaders/streaming/Lumen settle
}

void AKBPlayerController::TickShots(float DeltaTime)
{
	ShotTimer -= DeltaTime;
	if (ShotTimer > 0.f) return;
	static const TCHAR* Names[] = { TEXT("01_exterior"), TEXT("02_exterior_orbit"), TEXT("03_groundfloor"),
		TEXT("04_shop_selected"), TEXT("05_atrium"), TEXT("06_shop_interior"), TEXT("07_frontage") };
	// a screenshot is written a frame or two after the request, so the camera must stay put until it is
	// done: phase 0 = shot, phase 1 = second shot 0.4 s later (flicker check on 3 views), then move on
	if (ShotStep >= 0 && ShotPhase < 2)
	{
		const bool bPair = (ShotStep == 0 || ShotStep == 2 || ShotStep == 4);
		// steps 7+ visit every walk-through button's viewpoint (button check)
		const FString Base = ShotStep < 7 ? FString(Names[ShotStep])
			: FString::Printf(TEXT("%02d_vp_%s"), ShotStep + 1, Data.Viewpoints.IsValidIndex(ShotStep - 7)
				? *Data.Viewpoints[ShotStep - 7].Name.Replace(TEXT(" "), TEXT("_")) : TEXT("x"));
		const FString Name = Base + (ShotPhase == 1 ? TEXT("_b") : TEXT(""));
		FScreenshotRequest::RequestScreenshot(Name, true, false);
		const AKBPawn* SP = KBPawn();
		UE_LOG(LogTemp, Display, TEXT("KB: shot %s cam=%s rot=%s flying=%d dt=%.3f"), *Name,
			PlayerCameraManager ? *PlayerCameraManager->GetCameraLocation().ToCompactString() : TEXT("-"),
			PlayerCameraManager ? *PlayerCameraManager->GetCameraRotation().ToCompactString() : TEXT("-"),
			SP ? (int32)SP->IsFlying() : -1, DeltaTime);
		ShotPhase = (ShotPhase == 0 && bPair) ? 1 : 2;
		ShotTimer = 0.4f;
		return;
	}
	ShotPhase = 0;
	++ShotStep;
	ShotTimer = 7.f;
	AKBPawn* P = KBPawn();
	switch (ShotStep)
	{
	case 0: GoExterior(); break;
	case 1: if (P) P->FlyToOrbit(Data.ToUE(FVector(66, 74, 20)), 22000.f, Data.YawToUE(150.f), -18.f); break;
	case 2: GoGroundFloor(); ShotTimer = 9.f; break;
	case 3:
	{
		// pick a mid-size shop near the south frontage
		AKBShopVolume* Best = nullptr; float BestD = 1e30f;
		const FVector Target = Data.ToUE(FVector(78, 36, 0.5));
		for (AKBShopVolume* V : Volumes)
			if (V) { float D = FVector::DistSquared(V->GetCentroidUE(), Target); if (D < BestD) { BestD = D; Best = V; } }
		OnShopClicked(Best);
		break;
	}
	case 4: GoViewpoint(0); break;
	case 5:
	{
		AKBShopVolume* S = nullptr;
		const FVector Target = Data.ToUE(FVector(78, 36, 0.5)); float BestD = 1e30f;
		for (AKBShopVolume* V : Volumes)
			if (V) { float D = FVector::DistSquared(V->GetCentroidUE(), Target); if (D < BestD) { BestD = D; S = V; } }
		if (S) { Selected = S; WalkIntoSelected(); }
		break;
	}
	case 6: GoViewpoint(FMath::Min(3, Data.Viewpoints.Num() - 1)); break;
	default:
		if (Data.Viewpoints.IsValidIndex(ShotStep - 7)) { GoViewpoint(ShotStep - 7); break; }
		ConsoleCommand(TEXT("quit")); bShots = false; break;
	}
}

void AKBPlayerController::EndPlay(const EEndPlayReason::Type Reason)
{
	if (Hud.IsValid() && GEngine && GEngine->GameViewport)
		GEngine->GameViewport->RemoveAllViewportWidgets();
	Hud.Reset();
	Super::EndPlay(Reason);
}

void AKBPlayerController::LoadAndSpawn()
{
	const FString Path = FPaths::ProjectContentDir() / TEXT("Data/shops.json");
	if (!Data.Load(Path, LoadError))
	{
		UE_LOG(LogTemp, Error, TEXT("KB: %s"), *LoadError);
		return;
	}
	UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/KB/Materials/M_StatusVolume.M_StatusVolume"));
	for (const FKBShop& S : Data.Shops)
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AKBShopVolume* V = GetWorld()->SpawnActor<AKBShopVolume>(AKBShopVolume::StaticClass(), FTransform::Identity, P);
		if (!V) continue;
		V->Init(S, Data, Mat);
		V->SetVolumeVisible(false);
		Volumes.Add(V);
	}
	UE_LOG(LogTemp, Log, TEXT("KB: %d shops, %d viewpoints"), Volumes.Num(), Data.Viewpoints.Num());
}

int32 AKBPlayerController::CountStatus(const FString& Status) const
{
	int32 N = 0;
	for (const FKBShop& S : Data.Shops) if (S.Status.Equals(Status, ESearchCase::IgnoreCase)) ++N;
	return N;
}

void AKBPlayerController::SetVolumesVisible(bool bOn)
{
	for (AKBShopVolume* V : Volumes) if (V) V->SetVolumeVisible(bOn);
}

void AKBPlayerController::SetAboveHidden(bool bHide)
{
	// instant toggle (no lift animation): moving the 5M-triangle upper building every frame invalidated
	// Lumen and shadow caches and caused stutter. Static actors can still be hidden.
	if (bAboveHidden == bHide) return;
	bAboveHidden = bHide;
	for (FAboveActor& A : Above)
		if (AActor* Act = A.Actor.Get()) { Act->SetActorHiddenInGame(bHide); Act->SetActorEnableCollision(!bHide); }
}

void AKBPlayerController::SetExposure(float MinEV, float MaxEV)
{
	// a narrow, per-view exposure window: stops the picture "breathing" as the camera moves
	APostProcessVolume* V = PPV.Get();
	if (!V) return;
	FPostProcessSettings& S = V->Settings;
	S.bOverride_AutoExposureMinBrightness = S.bOverride_AutoExposureMaxBrightness = true;
	S.AutoExposureMinBrightness = MinEV;
	S.AutoExposureMaxBrightness = MaxEV;
	S.bOverride_AutoExposureSpeedUp = S.bOverride_AutoExposureSpeedDown = true;
	S.AutoExposureSpeedUp = 1.5f;
	S.AutoExposureSpeedDown = 1.5f;
}

void AKBPlayerController::GoExterior()
{
	Mode = EKBMode::Exterior;
	ActiveViewpoint = -1;
	ClearSelection();
	SetAboveHidden(false);
	SetExposure(12.8f, 13.4f);
	SetVolumesVisible(false);
	if (AKBPawn* P = KBPawn())
	{
		const FVector Focus = Data.ToUE(FVector(66, 74, 25));
		P->FlyToOrbit(Focus, 26000.f, Data.YawToUE(-35.f) + 0.f, -24.f);
	}
}

void AKBPlayerController::GoGroundFloor()
{
	Mode = EKBMode::GroundFloor;
	ActiveViewpoint = -1;
	ClearSelection();
	SetAboveHidden(true);
	SetExposure(12.8f, 13.4f);
	SetVolumesVisible(true);
	if (AKBPawn* P = KBPawn())
	{
		const FVector Focus = Data.ToUE(FVector(66, 74, 0.5));
		P->FlyToOrbit(Focus, 17000.f, Data.YawToUE(-60.f), -58.f);
	}
}

void AKBPlayerController::GoViewpoint(int32 Index)
{
	if (!Data.Viewpoints.IsValidIndex(Index)) return;
	const FKBViewpoint& VP = Data.Viewpoints[Index];
	Mode = EKBMode::Interior;
	ActiveViewpoint = Index;
	ClearSelection();          // the shop card must not linger over a walk-through
	SetAboveHidden(false);
	SetVolumesVisible(false);
	SetExposure(9.0f, 11.5f);
	if (AKBPawn* P = KBPawn())
		P->FlyToInterior(Data.ToUE(VP.Loc), Data.YawToUE(VP.Yaw), VP.Pitch, VP.Fov, 2.0f);
}

void AKBPlayerController::WalkIntoSelected()
{
	AKBShopVolume* S = Selected.Get();
	if (!S) return;
	const FKBShop& Shop = S->GetShop();
	// a named viewpoint for this shop wins; otherwise stand in the shop looking at its centre
	for (int32 i = 0; i < Data.Viewpoints.Num(); ++i)
		if (Data.Viewpoints[i].Name.Equals(Shop.Id, ESearchCase::IgnoreCase)) { GoViewpoint(i); return; }

	// stand near the vertex farthest from the centroid, looking back across the shop
	FVector2D Far = Shop.Centroid; float Best = -1;
	for (const FVector2D& Q : Shop.Poly) { float D = FVector2D::DistSquared(Q, Shop.Centroid); if (D > Best) { Best = D; Far = Q; } }
	const FVector2D Eye2 = FMath::Lerp(Shop.Centroid, Far, 0.7f);
	const FVector Eye = Data.ToUE(FVector(Eye2.X, Eye2.Y, Shop.FloorZ + 1.6f));
	const FVector Look = Data.ToUE(FVector(Shop.Centroid.X, Shop.Centroid.Y, Shop.FloorZ + 1.4f));
	const FRotator R = (Look - Eye).Rotation();
	Mode = EKBMode::Interior;
	ActiveViewpoint = -1;
	ClearSelection();
	SetAboveHidden(false);
	SetVolumesVisible(false);
	SetExposure(8.5f, 11.0f);
	if (AKBPawn* P = KBPawn()) P->FlyToInterior(Eye, R.Yaw, -4.f, 80.f, 2.0f);
}

void AKBPlayerController::ClearSelection()
{
	if (AKBShopVolume* S = Selected.Get()) S->SetSelected(false);
	Selected.Reset();
}

void AKBPlayerController::OnShopHovered(AKBShopVolume* Shop) { Hovered = Shop; }

void AKBPlayerController::QuitShowcase() { ConsoleCommand(TEXT("quit")); }

void AKBPlayerController::OnShopClicked(AKBShopVolume* Shop)
{
	if (bDragging || Mode != EKBMode::GroundFloor || !Shop) return;
	ClearSelection();
	Selected = Shop;
	Shop->SetSelected(true);
	if (AKBPawn* P = KBPawn())
		P->FlyToOrbit(Shop->GetCentroidUE(), 5500.f, Data.YawToUE(-60.f), -52.f, 1.2f);
}

void AKBPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);

	if (bNeedInitialView && KBPawn()) { GoExterior(); bNeedInitialView = false; }
	if (bShots) TickShots(DeltaTime);

	// mouse: LMB drag = orbit/look, RMB/MMB drag = pan, wheel = zoom
	float MX, MY;
	if (!GetMousePosition(MX, MY)) return;
	const FVector2D Mouse(MX, MY);
	AKBPawn* P = KBPawn();
	if (!P) return;

	if (WasInputKeyJustPressed(EKeys::LeftMouseButton) || WasInputKeyJustPressed(EKeys::RightMouseButton) || WasInputKeyJustPressed(EKeys::MiddleMouseButton))
	{
		PressMouse = Mouse; bDragging = false;
	}
	const FVector2D D = Mouse - LastMouse;
	if (IsInputKeyDown(EKeys::LeftMouseButton))
	{
		if (FVector2D::Distance(Mouse, PressMouse) > 6.f) bDragging = true;
		if (bDragging) P->AddOrbitInput(D.X * 0.25f, -D.Y * 0.2f);
	}
	else if (IsInputKeyDown(EKeys::RightMouseButton) || IsInputKeyDown(EKeys::MiddleMouseButton))
	{
		if (FVector2D::Distance(Mouse, PressMouse) > 6.f) bDragging = true;
		P->AddPanInput(D.X, D.Y);
	}
	if (WasInputKeyJustReleased(EKeys::LeftMouseButton))
	{
		// let the click event (fired on release) see bDragging, then reset next frame
		GetWorldTimerManager().SetTimerForNextTick([this]() { bDragging = false; });
	}
	if (WasInputKeyJustPressed(EKeys::MouseScrollUp)) P->AddZoomInput(1.f);
	if (WasInputKeyJustPressed(EKeys::MouseScrollDown)) P->AddZoomInput(-1.f);
	if (WasInputKeyJustPressed(EKeys::Escape) && Mode == EKBMode::Interior) GoGroundFloor();
	LastMouse = Mouse;
}
