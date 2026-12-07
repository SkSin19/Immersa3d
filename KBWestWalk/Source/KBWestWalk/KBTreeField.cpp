#include "KBTreeField.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"

AKBTreeField::AKBTreeField()
{
	PrimaryActorTick.bCanEverTick = false;
	Instances = CreateDefaultSubobject<UHierarchicalInstancedStaticMeshComponent>(TEXT("Instances"));
	RootComponent = Instances;
	Instances->SetMobility(EComponentMobility::Static);
	Instances->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	// keep foliage out of Lumen's scene: thousands of cards overflow its surface cache (-> flickering light)
	Instances->bAffectDistanceFieldLighting = false;
	Instances->bAffectDynamicIndirectLighting = false;
}

void AKBTreeField::SetInstances(UStaticMesh* Mesh, const TArray<FTransform>& Transforms, float CullDistance, bool bCastShadow)
{
	Instances->ClearInstances();
	Instances->SetStaticMesh(Mesh);
	Instances->SetCullDistances(static_cast<int32>(CullDistance * 0.8f), static_cast<int32>(CullDistance));
	Instances->SetCastShadow(bCastShadow);
	Instances->AddInstances(Transforms, false, true);
	Instances->MarkRenderStateDirty();
}
