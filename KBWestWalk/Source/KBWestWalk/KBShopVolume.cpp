#include "KBShopVolume.h"
#include "KBPlayerController.h"
#include "ProceduralMeshComponent.h"
#include "Components/TextRenderComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Kismet/GameplayStatics.h"

AKBShopVolume::AKBShopVolume()
{
	PrimaryActorTick.bCanEverTick = false;
	Mesh = CreateDefaultSubobject<UProceduralMeshComponent>(TEXT("Volume"));
	RootComponent = Mesh;
	Mesh->bUseAsyncCooking = true;
	Mesh->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	Mesh->SetCollisionResponseToAllChannels(ECR_Ignore);
	Mesh->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	Mesh->CastShadow = false;
	Mesh->bAffectDistanceFieldLighting = false;
	Mesh->bAffectDynamicIndirectLighting = false;

	Label = CreateDefaultSubobject<UTextRenderComponent>(TEXT("Label"));
	Label->SetupAttachment(Mesh);
	Label->SetHorizontalAlignment(EHTA_Center);
	Label->SetVerticalAlignment(EVRTA_TextCenter);
	Label->SetWorldSize(120.f);
	Label->SetTextRenderColor(FColor::White);
	Label->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Label->CastShadow = false;
}

FLinearColor AKBShopVolume::StatusColor(const FString& Status)
{
	if (Status.Equals(TEXT("sold"), ESearchCase::IgnoreCase))  return FLinearColor(0.85f, 0.12f, 0.10f);
	if (Status.Equals(TEXT("hold"), ESearchCase::IgnoreCase))  return FLinearColor(0.95f, 0.70f, 0.08f);
	return FLinearColor(0.10f, 0.80f, 0.30f);
}

void AKBShopVolume::Init(const FKBShop& InShop, const FKBData& Data, UMaterialInterface* BaseMat)
{
	Shop = InShop;
	const float Z0 = Shop.FloorZ + 0.02f;
	const float Z1 = Shop.FloorZ + FMath::Max(Shop.Height, 0.5f);
	const bool bFlip = (Data.SX * Data.SY) < 0.f;

	TArray<FVector> V;
	TArray<int32> T;
	TArray<FVector> N;
	const int32 Np = Shop.Poly.Num();

	// top cap (+ bottom cap) from the precomputed triangulation
	for (int32 i = 0; i < Np; ++i) { V.Add(Data.ToUE2(Shop.Poly[i], Z1)); N.Add(FVector::UpVector); }
	for (int32 i = 0; i < Np; ++i) { V.Add(Data.ToUE2(Shop.Poly[i], Z0)); N.Add(FVector::DownVector); }
	for (int32 t = 0; t + 2 < Shop.Tris.Num(); t += 3)
	{
		int32 a = Shop.Tris[t], b = Shop.Tris[t + 1], c = Shop.Tris[t + 2];
		if (bFlip) Swap(b, c);
		T.Append({ a, c, b });                 // top (UE is left-handed: clockwise from above)
		T.Append({ Np + a, Np + b, Np + c });  // bottom
	}
	// side walls
	for (int32 i = 0; i < Np; ++i)
	{
		const int32 j = (i + 1) % Np;
		const int32 Base = V.Num();
		V.Add(Data.ToUE2(Shop.Poly[i], Z0)); V.Add(Data.ToUE2(Shop.Poly[j], Z0));
		V.Add(Data.ToUE2(Shop.Poly[j], Z1)); V.Add(Data.ToUE2(Shop.Poly[i], Z1));
		const FVector E = (V[Base + 1] - V[Base]).GetSafeNormal();
		const FVector Out = FVector::CrossProduct(E, FVector::UpVector);
		for (int k = 0; k < 4; ++k) N.Add(Out);
		T.Append({ Base, Base + 2, Base + 1, Base, Base + 3, Base + 2 });
	}

	Mesh->bUseComplexAsSimpleCollision = true;
	Mesh->CreateMeshSection(0, V, T, N, TArray<FVector2D>(), TArray<FColor>(), TArray<FProcMeshTangent>(), true);
	Mesh->bCastDynamicShadow = false;

	if (BaseMat)
	{
		MID = UMaterialInstanceDynamic::Create(BaseMat, this);
		Mesh->SetMaterial(0, MID);
	}

	CentroidUE = Data.ToUE2(Shop.Centroid, Z1);
	Label->SetWorldLocation(CentroidUE + FVector(0, 0, 30.f));
	Label->SetWorldRotation(FRotator(90.f, 180.f, 0.f)); // face up, readable from the overview camera
	Label->SetText(FText::FromString(Shop.Id));
	const float Size = FMath::Clamp(FMath::Sqrt(FMath::Max(Shop.AreaM2, 4.f)) * 28.f, 60.f, 220.f);
	Label->SetWorldSize(Size);
	ApplyLook();
}

void AKBShopVolume::ApplyLook()
{
	if (!MID) return;
	FLinearColor C = StatusColor(Shop.Status);
	float Opacity = 0.28f, Glow = 0.4f;
	if (bHover) { Opacity = 0.45f; Glow = 1.2f; }
	if (bSelected) { Opacity = 0.55f; Glow = 2.0f; C = FMath::Lerp(C, FLinearColor::White, 0.25f); }
	MID->SetVectorParameterValue(TEXT("Color"), C);
	MID->SetScalarParameterValue(TEXT("Opacity"), Opacity);
	MID->SetScalarParameterValue(TEXT("Glow"), Glow);
}

void AKBShopVolume::SetHighlighted(bool bOn) { bHover = bOn; ApplyLook(); }
void AKBShopVolume::SetSelected(bool bOn) { bSelected = bOn; ApplyLook(); }

void AKBShopVolume::SetVolumeVisible(bool bOn)
{
	SetActorHiddenInGame(!bOn);
	SetActorEnableCollision(bOn);
}

void AKBShopVolume::NotifyActorBeginCursorOver()
{
	Super::NotifyActorBeginCursorOver();
	SetHighlighted(true);
	if (AKBPlayerController* PC = Cast<AKBPlayerController>(UGameplayStatics::GetPlayerController(this, 0)))
		PC->OnShopHovered(this);
}

void AKBShopVolume::NotifyActorEndCursorOver()
{
	Super::NotifyActorEndCursorOver();
	SetHighlighted(false);
	if (AKBPlayerController* PC = Cast<AKBPlayerController>(UGameplayStatics::GetPlayerController(this, 0)))
		PC->OnShopHovered(nullptr);
}

void AKBShopVolume::NotifyActorOnReleased(FKey ButtonReleased)
{
	Super::NotifyActorOnReleased(ButtonReleased);
	if (AKBPlayerController* PC = Cast<AKBPlayerController>(UGameplayStatics::GetPlayerController(this, 0)))
		PC->OnShopClicked(this);
}
