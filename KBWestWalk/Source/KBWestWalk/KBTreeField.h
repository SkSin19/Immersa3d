#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "KBTreeField.generated.h"

class UHierarchicalInstancedStaticMeshComponent;
class UStaticMesh;

/** Many copies of one mesh (trees, shrubs, street lights) drawn as GPU instances: one cheap draw call. */
UCLASS()
class KBWESTWALK_API AKBTreeField : public AActor
{
	GENERATED_BODY()

public:
	AKBTreeField();

	/** Replace all instances. Called from the level-build Python script. */
	UFUNCTION(BlueprintCallable, Category = "KB")
	void SetInstances(UStaticMesh* Mesh, const TArray<FTransform>& Transforms, float CullDistance = 60000.f, bool bCastShadow = true);

	UPROPERTY(VisibleAnywhere, Category = "KB")
	TObjectPtr<UHierarchicalInstancedStaticMeshComponent> Instances;
};
