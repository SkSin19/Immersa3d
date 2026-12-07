#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "KBData.h"
#include "KBShopVolume.generated.h"

class UProceduralMeshComponent;
class UMaterialInstanceDynamic;
class UTextRenderComponent;

// Translucent, status-coloured extrusion of one shop's plan outline.
UCLASS()
class KBWESTWALK_API AKBShopVolume : public AActor
{
	GENERATED_BODY()

public:
	AKBShopVolume();

	void Init(const FKBShop& InShop, const FKBData& Data, UMaterialInterface* BaseMat);
	void SetHighlighted(bool bOn);
	void SetSelected(bool bOn);
	void SetVolumeVisible(bool bOn);

	const FKBShop& GetShop() const { return Shop; }
	FVector GetCentroidUE() const { return CentroidUE; }

	static FLinearColor StatusColor(const FString& Status);

protected:
	virtual void NotifyActorBeginCursorOver() override;
	virtual void NotifyActorEndCursorOver() override;
	virtual void NotifyActorOnReleased(FKey ButtonReleased) override;

private:
	void ApplyLook();

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UProceduralMeshComponent> Mesh;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UTextRenderComponent> Label;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> MID;

	FKBShop Shop;
	FVector CentroidUE = FVector::ZeroVector;
	bool bHover = false;
	bool bSelected = false;
};
